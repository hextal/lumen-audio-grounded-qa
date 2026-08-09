FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv
WORKDIR /app
ENV FASTEMBED_CACHE_PATH=/app/.model_cache
COPY requirements.txt .
RUN uv pip install --system --no-cache -r requirements.txt
# Pre-download the local embedding model at build time so the container starts
# fast and needs no network for retrieval.
RUN python -c "from fastembed import TextEmbedding; TextEmbedding('BAAI/bge-small-en-v1.5')"
COPY . .
EXPOSE 5000
# gunicorn rather than the Flask dev server; --preload + WARM_INDEX builds the
# vector index once at startup. One worker with threads (not multiple workers)
# keeps a single copy of the ONNX embedding model in memory, which matters on
# small free-tier instances. Shell form so hosts that inject $PORT are honoured.
ENV WARM_INDEX=1
CMD ["sh", "-c", "gunicorn --preload -w 1 --threads 4 -t 90 -b 0.0.0.0:${PORT:-5000} app:app"]
