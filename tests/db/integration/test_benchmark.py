import pytest
import asyncio
import time
import statistics
from dataclasses import dataclass


@dataclass
class BenchMetrics:
    executor_name: str
    concurrency: int
    total_ops: int
    total_time: float
    rps: float
    p95_ms: float
    errors: int


async def run_scaling_benchmark(executor, total_ops, concurrency):
    sem = asyncio.Semaphore(concurrency)
    latencies = []
    errors = 0

    async def worker(i):
        nonlocal errors
        async with sem:
            start_op = time.perf_counter()
            try:
                # We only send 'name', letting 'id' autoincrement
                await asyncio.wait_for(
                    executor.execute_update(
                        "INSERT INTO users (name) VALUES (:name)",
                        {"name": f"user_load_test_{i}"}
                    ),
                    timeout=5.0
                )
            except (asyncio.TimeoutError, Exception) as e:
                errors += 1
            finally:
                latencies.append((time.perf_counter() - start_op) * 1000)

    start_bench = time.perf_counter()
    await asyncio.gather(*(worker(i) for i in range(total_ops)))
    duration = time.perf_counter() - start_bench

    return BenchMetrics(
        executor_name=executor.__class__.__name__,
        concurrency=concurrency,
        total_ops=total_ops,
        total_time=duration,
        rps=total_ops / duration,
        p95_ms=statistics.quantiles(latencies, n=20)[18] if latencies else 0,
        errors=errors
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("concurrency", [10, 50, 100])
async def test_high_load_scaling(executor, concurrency):
    await executor.execute_update("DROP TABLE IF EXISTS users")

    create_sql = "CREATE TABLE users (id SERIAL PRIMARY KEY, name TEXT)" if "Postgres" in executor.__class__.__name__ else \
        "CREATE TABLE users (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT)"

    await executor.execute_update(create_sql)

    total_ops = 1000
    result = await run_scaling_benchmark(executor, total_ops, concurrency)

    print(f"\n{'=' * 20} {result.executor_name} {'=' * 20}")
    print(f"Concurrency : {result.concurrency} workers")
    print(f"Throughput  : {result.rps:.2f} req/s")
    print(f"P95 Latency : {result.p95_ms:.2f} ms")
    print(f"Failures    : {result.errors}")
    print(f"{'=' * 50}")

    assert result.errors == 0, f"Benchmark failed for {result.executor_name} at concurrency {concurrency}"