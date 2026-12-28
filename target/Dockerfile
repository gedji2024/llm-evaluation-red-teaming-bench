FROM docker.io/library/node:22-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM docker.io/library/python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
RUN useradd --create-home app && mkdir -p /app/data && chown -R app /app
WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt
COPY corpus_manifest.json ./
COPY assistant/ assistant/
COPY --from=web /web/dist web/dist
RUN chown app corpus_manifest.json
USER app
EXPOSE 8000
# The legal texts and the embedding model are downloaded at the first start.
CMD ["uvicorn", "assistant.api:app", "--host", "0.0.0.0", "--port", "8000"]
