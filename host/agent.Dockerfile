FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends git curl ca-certificates chromium fonts-liberation librsvg2-bin antiword unrtf && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir pypdf python-docx openpyxl python-pptx Pillow playwright==1.56.0
COPY --chmod=644 host/review_site.py /usr/local/bin/wpsass-review-site
RUN useradd --uid 10001 --create-home agent
USER 10001:10001
WORKDIR /work
