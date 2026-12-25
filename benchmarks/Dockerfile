# One image for everything: the servers, Postgres and the load generator.
# Build it from the project folder: docker build -f benchmarks/Dockerfile .
ARG BASE=ubuntu:24.04
FROM ${BASE}
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        python3 python3-venv postgresql-16 wrk ca-certificates \
    && rm -rf /var/lib/apt/lists/*
RUN python3 -m venv /venv
ENV PATH=/venv/bin:/usr/lib/postgresql/16/bin:$PATH PYTHONUNBUFFERED=1
COPY benchmarks/requirements.txt /bench/
RUN pip install --no-cache-dir -r /bench/requirements.txt
COPY pyproject.toml README.md /src/
COPY pydetta /src/pydetta
RUN pip install --no-cache-dir "/src[postgres]"
COPY benchmarks/ /bench/
WORKDIR /bench/apps
