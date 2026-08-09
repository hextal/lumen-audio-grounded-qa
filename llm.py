"""
Thin LLM wrapper used by app.py.

Chat completions go to any OpenAI-compatible API (OpenRouter by default — see
.env.example; OpenAI/Azure/vLLM work by changing LLM_API_BASE):
    LLM_API_BASE    e.g. https://openrouter.ai/api/v1
    LLM_API_KEY     your API key
    LLM_CHAT_MODEL  e.g. openai/gpt-4o-mini

Embeddings run locally via fastembed (small ONNX model, no API key, no network
at query time — OpenRouter has no /embeddings endpoint, and a 6-doc KB doesn't
need a hosted one):
    LLM_EMBED_MODEL e.g. BAAI/bge-small-en-v1.5
"""

import os

import requests
from dotenv import load_dotenv

load_dotenv()  # the compose file injects .env; this covers `python app.py` too

API_BASE = os.environ.get("LLM_API_BASE", "https://openrouter.ai/api/v1")
API_KEY = os.environ.get("LLM_API_KEY", "")
EMBED_MODEL = os.environ.get("LLM_EMBED_MODEL", "BAAI/bge-small-en-v1.5")
CHAT_MODEL = os.environ.get("LLM_CHAT_MODEL", "openai/gpt-4o-mini")

_HEADERS = {"Authorization": f"Bearer {API_KEY}", "Content-Type": "application/json"}


class LLMError(Exception):
    """Raised when the upstream chat API fails; app.py maps this to a 502."""


_embedder = None


def _get_embedder():
    global _embedder
    if _embedder is None:
        from fastembed import TextEmbedding

        _embedder = TextEmbedding(
            EMBED_MODEL, cache_dir=os.environ.get("FASTEMBED_CACHE_PATH")
        )
    return _embedder


def embed(texts):
    """Return a list of passage embedding vectors, one per input string."""
    return [v.tolist() for v in _get_embedder().passage_embed(list(texts))]


def embed_query(text):
    """Return one embedding vector for a search query.

    bge-style models embed queries with a retrieval instruction prefix, which
    fastembed's query_embed applies; using it for queries (and passage_embed for
    documents) measurably improves ranking vs embedding both sides identically.
    """
    return next(_get_embedder().query_embed(text)).tolist()


def complete(system, user):
    """Return the model's text reply to a system + user prompt."""
    try:
        resp = requests.post(
            f"{API_BASE}/chat/completions",
            headers=_HEADERS,
            json={
                "model": CHAT_MODEL,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "temperature": 0,
            },
            timeout=60,
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"]
    except (requests.RequestException, KeyError, IndexError, ValueError) as e:
        raise LLMError(f"chat completion failed: {e}") from e
