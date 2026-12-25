# Benchmark results

Requests per second (higher is better):

| | pydetta | starlette | litestar | fastapi |
|---|---:|---:|---:|---:|
| Small JSON response | **19,733** | 16,132 | 13,583 | 10,133 |
| Path and query parameters | **17,105** | 14,973 | 11,321 | 8,266 |
| Validated JSON body | **14,078** | 13,038 | 9,611 | 8,546 |
| One row from Postgres | **6,782** | 6,672 | 5,262 | 3,928 |

99th percentile latency in milliseconds (lower is better):

| | pydetta | starlette | litestar | fastapi |
|---|---:|---:|---:|---:|
| Small JSON response | **4.0** | 5.2 | 5.7 | 7.5 |
| Path and query parameters | **4.6** | 5.3 | 6.7 | 9.3 |
| Validated JSON body | **5.9** | 6.4 | 7.9 | 9.1 |
| One row from Postgres | 15.4 | **15.2** | 21.3 | 28.4 |

Median of 4 rounds of 6 s with 64 connections, with 0 other routes in each app. The largest spread between rounds was 47%.

Versions: python 3.12.3, pydetta 0.1.0, starlette 1.11.2, litestar 2.25.0, fastapi 0.168.4, uvicorn 0.58.0, pydantic 2.14.4.
Machine: 2 CPU cores, x86_64. The server used one core and 512 MB.
Measured on a slightly earlier version than the main results, before the database code was reorganized.
