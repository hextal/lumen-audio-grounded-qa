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
CMD ["python", "app.py"]
