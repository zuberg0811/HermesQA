FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
# eval/ và repo mẫu được bind-mount từ host (uid khác root trong container): git từ 2.35 từ chối "dubious ownership"
RUN git config --system --add safe.directory '*'
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
COPY tools ./tools
ENV PYTHONUNBUFFERED=1
