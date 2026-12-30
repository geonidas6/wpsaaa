FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends git curl ca-certificates chromium fonts-liberation && rm -rf /var/lib/apt/lists/*
RUN useradd --uid 10001 --create-home agent
USER 10001:10001
WORKDIR /work
