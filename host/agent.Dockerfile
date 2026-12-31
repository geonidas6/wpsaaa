FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends git curl ca-certificates chromium fonts-liberation antiword unrtf && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir pypdf python-docx openpyxl python-pptx
RUN useradd --uid 10001 --create-home agent
USER 10001:10001
WORKDIR /work
