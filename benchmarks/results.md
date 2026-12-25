# Benchmark results

Requests per second (higher is better):

| | pydetta | starlette | litestar | fastapi |
|---|---:|---:|---:|---:|
| Small JSON response | **19,432** | 13,796 | 13,682 | 8,452 |
| Path and query parameters | **17,526** | 12,421 | 11,595 | 7,175 |
| Validated JSON body | **14,974** | 11,573 | 9,781 | 7,283 |
| One row from Postgres | **6,420** | 6,153 | 5,453 | 4,470 |

99th percentile latency in milliseconds (lower is better):

| | pydetta | starlette | litestar | fastapi |
|---|---:|---:|---:|---:|
| Small JSON response | **4.8** | 5.3 | 5.5 | 8.3 |
| Path and query parameters | **4.8** | 5.7 | 6.1 | 9.6 |
| Validated JSON body | **6.2** | 7.0 | 9.3 | 9.6 |
| One row from Postgres | **12.6** | 16.2 | 19.5 | 25.4 |

Median of 4 rounds of 6 s with 64 connections, with 50 other routes in each app. The largest spread between rounds was 23%.

Versions: python 3.12.3, pydetta 0.1.0, starlette 1.11.2, litestar 2.25.0, fastapi 0.168.4, uvicorn 0.58.0, pydantic 2.14.4.
Machine: 2 CPU cores, x86_64. The server used one core and 512 MB.
