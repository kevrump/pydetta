# Benchmark results

Requests per second (higher is better):

| | pydetta | starlette | litestar | fastapi |
|---|---:|---:|---:|---:|
| Small JSON response | **19,821** | 13,770 | 13,548 | 8,496 |
| Path and query parameters | **17,226** | 12,473 | 11,540 | 7,215 |
| Validated JSON body | **14,815** | 11,521 | 9,890 | 7,268 |
| One row from Postgres | **6,812** | 6,297 | 5,389 | 4,022 |

99th percentile latency in milliseconds (lower is better):

| | pydetta | starlette | litestar | fastapi |
|---|---:|---:|---:|---:|
| Small JSON response | **3.6** | 5.0 | 5.5 | 8.9 |
| Path and query parameters | **4.2** | 5.6 | 6.5 | 10.2 |
| Validated JSON body | **4.9** | 6.3 | 7.7 | 10.0 |
| One row from Postgres | 14.1 | **14.0** | 20.6 | 20.5 |

Median of 4 rounds of 6 s with 64 connections, with 50 other routes in each app. The largest spread between rounds was 22%.

Versions: python 3.12.3, pydetta 0.1.0, starlette 1.11.2, litestar 2.25.0, fastapi 0.168.4, uvicorn 0.58.0, pydantic 2.14.4.
Machine: 2 CPU cores, x86_64. The server used one core and 512 MB.
