"""
Compare pydetta with other frameworks in Docker. Needs only Docker and Python 3.

    python benchmarks/run.py

Every framework gets the same image, server (uvicorn, one worker), CPU core and memory.
Postgres and the load generator run in their own containers on the other cores.
"""
import argparse
import json
import platform
import statistics
import subprocess
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IMAGE, NETWORK = "pydetta-bench", "pydetta-bench"
FRAMEWORKS = ["pydetta", "starlette", "litestar", "fastapi"]
SCENARIOS = {
    "json": "Small JSON response",
    "items": "Path and query parameters",
    "create": "Validated JSON body",
    "users": "One row from Postgres",
}
EXPECTED = {
    "json": ("GET", "/json", None, {"message": "Hello, World!"}),
    "items": ("GET", "/items/7?q=hello", None, {"id": 7, "q": "hello"}),
    "create": ("POST", "/items", {"name": "a", "price": 1}, {"name": "a", "price": 1.0, "tags": []}),
    "users": ("GET", "/users/7", None, {"id": 7, "name": "user 7", "email": "user7@example.com"}),
}
CHECK = """
import json, sys, urllib.request
for name, (method, path, body, expected) in json.loads(sys.argv[1]).items():
    data = json.dumps(body).encode() if body else None
    request = urllib.request.Request("http://server:8000" + path, data, {"Content-Type": "application/json"}, method=method)
    got = json.load(urllib.request.urlopen(request, timeout=5))
    assert got == expected, (name, got)
"""


def docker(*args: str, check: bool = True) -> str:
    result = subprocess.run(["docker", *args], capture_output=True, text=True)
    if check and result.returncode:
        raise SystemExit(f"docker {' '.join(args[:3])}... failed:\n{result.stdout}{result.stderr}")
    return result.stdout


def remove(*names: str) -> None:
    docker("rm", "-f", *names, check=False)


def wait_until_ok(what: str, *command: str) -> None:
    for _ in range(60):
        result = subprocess.run(["docker", *command], capture_output=True, text=True)
        if result.returncode == 0:
            return
        time.sleep(0.5)
    raise SystemExit(f"{what} did not start correctly:\n{result.stdout}{result.stderr}")


def load(scenario: str, seconds: int, args: argparse.Namespace) -> tuple[float, float]:
    output = docker(
        "exec", "bench-load", "wrk", "-t1", f"-c{args.connections}", f"-d{seconds}s",
        "-s", "/bench/requests.lua", "http://server:8000", "--", scenario,
    )
    line = next(line for line in output.splitlines() if line.startswith("RESULT"))
    requests, p99, errors = map(float, line.split()[1:])
    if errors:
        raise SystemExit(f"{int(errors)} failed requests in {scenario}")
    return requests, p99


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--seconds", type=int, default=8, help="per scenario and round")
    parser.add_argument("--connections", type=int, default=64)
    parser.add_argument("--other-routes", type=int, default=50, help="unused routes registered in each app")
    parser.add_argument("--output", type=Path, default=ROOT / "benchmarks/results.md")
    parser.add_argument("--image", help="use this image instead of building one")
    args = parser.parse_args()

    image = args.image or IMAGE
    if not args.image:
        print("Building the image...")
        docker("build", "-t", IMAGE, "-f", str(ROOT / "benchmarks/Dockerfile"), str(ROOT))

    cpus = int(docker("info", "--format", "{{.NCPU}}"))
    if cpus < 2:
        raise SystemExit("Docker needs at least 2 CPU cores for a fair comparison.")
    others = f"1-{cpus - 1}"

    remove("bench-server", "bench-load", "bench-postgres")
    docker("network", "rm", NETWORK, check=False)
    docker("network", "create", NETWORK)
    results = {f: {s: [] for s in SCENARIOS} for f in FRAMEWORKS}
    try:
        docker("run", "-d", "--name", "bench-postgres", "--network", NETWORK, "--network-alias", "postgres",
               "--cpuset-cpus", others, image, "sh", "/bench/postgres.sh")
        docker("run", "-d", "--name", "bench-load", "--network", NETWORK, "--cpuset-cpus", others,
               image, "sleep", "infinity")
        wait_until_ok("Postgres", "exec", "bench-load", "psql", "-h", "postgres", "-U", "bench", "postgres",
                      "-c", "SELECT 1")
        versions = json.loads(docker("exec", "bench-load", "python", "-c", (
            "import json,platform;from importlib.metadata import version as v;"
            f"print(json.dumps({{'python':platform.python_version(),**{{n:v(n) for n in {FRAMEWORKS + ['uvicorn', 'pydantic']}}}}}))"
        )))

        for round_number in range(args.rounds):
            # A different order each round, so no framework always runs first
            shift = round_number % len(FRAMEWORKS)
            for framework in FRAMEWORKS[shift:] + FRAMEWORKS[:shift]:
                docker("run", "-d", "--name", "bench-server", "--network", NETWORK, "--network-alias", "server",
                       "--cpuset-cpus", "0", "--cpus", "1", "--memory", "512m",
                       "-e", f"OTHER_ROUTES={args.other_routes}", image,
                       "uvicorn", f"{framework}_app:app", "--host", "0.0.0.0", "--port", "8000",
                       "--workers", "1", "--loop", "uvloop", "--http", "httptools",
                       "--no-access-log", "--log-level", "warning")
                wait_until_ok(framework, "exec", "bench-load", "python", "-c", CHECK, json.dumps(EXPECTED))
                for scenario in SCENARIOS:
                    load(scenario, 2, args)  # Warm up
                    results[framework][scenario].append(load(scenario, args.seconds, args))
                remove("bench-server")
                print(f"round {round_number + 1}/{args.rounds}: {framework} done", flush=True)
    finally:
        remove("bench-server", "bench-load", "bench-postgres")
        docker("network", "rm", NETWORK, check=False)

    report = make_report(results, versions, cpus, args)
    args.output.write_text(report, encoding="utf-8")
    raw = {"versions": versions, "requests_per_second_and_p99_ms": results}
    args.output.with_suffix(".json").write_text(json.dumps(raw, indent=2) + "\n", encoding="utf-8")
    print("\n" + report)


def make_report(results: dict, versions: dict, cpus: int, args: argparse.Namespace) -> str:
    def table(index: int, form: str) -> list[str]:
        lines = ["| | " + " | ".join(FRAMEWORKS) + " |", "|---|" + "---:|" * len(FRAMEWORKS)]
        for scenario, title in SCENARIOS.items():
            medians = {f: statistics.median(run[index] for run in results[f][scenario]) for f in FRAMEWORKS}
            best = (max if index == 0 else min)(medians.values())
            cells = [f"**{v:{form}}**" if v == best else f"{v:{form}}" for v in medians.values()]
            lines.append(f"| {title} | " + " | ".join(cells) + " |")
        return lines

    spread = max(
        (max(r[0] for r in runs) - min(r[0] for r in runs)) / statistics.median(r[0] for r in runs)
        for by_scenario in results.values() for runs in by_scenario.values()
    )
    return "\n".join([
        "# Benchmark results", "",
        "Requests per second (higher is better):", "", *table(0, ",.0f"), "",
        "99th percentile latency in milliseconds (lower is better):", "", *table(1, ".1f"), "",
        f"Median of {args.rounds} rounds of {args.seconds} s with {args.connections} connections, "
        f"with {args.other_routes} other routes in each app. "
        f"The largest spread between rounds was {spread:.0%}.", "",
        "Versions: " + ", ".join(f"{name} {version}" for name, version in versions.items()) + ".",
        f"Machine: {cpus} CPU cores, {platform.machine()}. The server used one core and 512 MB.", "",
    ])


if __name__ == "__main__":
    main()
