import json
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

EXAMPLES = Path(__file__).parent.parent / "examples"


def call(method, url, body=None):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(url, data, {"Content-Type": "application/json"}, method=method)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=5) as response:
            raw = response.read()
            return response.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as error:
        return error.code, json.loads(error.read())


def test_example_app_runs_and_shuts_down(tmp_path):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "--app-dir", str(EXAMPLES), "todo:app", "--port", str(port)],
        cwd=tmp_path, env={"PYTHONPATH": str(EXAMPLES.parent), "PATH": ""},
    )
    try:
        url = f"http://127.0.0.1:{port}"
        for _ in range(100):
            try:
                health = call("GET", f"{url}/health")
                break
            except urllib.error.URLError:
                time.sleep(0.1)
        assert health == (200, {"status": "ok", "checks": {"SQLiteExecutor": "ok"}})

        lamp = {"id": 1, "title": "Buy a lamp", "done": False}
        assert call("POST", f"{url}/todos", {"title": "Buy a lamp"}) == (201, lamp)
        assert call("GET", f"{url}/todos") == (200, [lamp])
        assert call("PUT", f"{url}/todos/1", {"title": "Buy a lamp", "done": True}) == (200, {**lamp, "done": True})
        assert call("DELETE", f"{url}/todos/1") == (204, None)
        assert call("GET", f"{url}/todos/1") == (404, {"detail": "No such to-do"})

        server.send_signal(signal.SIGINT)
        server.wait(timeout=10)  # Hangs if the database pool is not closed
    finally:
        server.kill()
