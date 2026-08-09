"""
Lumen Audio — grounded Q&A over a knowledge base.

RAG pipeline:
  1. data/*.md is chunked per paragraph and embedded locally (rag.py + llm.py)
  2. /ask retrieves the top chunks by cosine similarity
  3. a similarity threshold gates generation: weak retrieval -> refuse without
     calling the LLM (guardrail layer 1)
  4. the model answers ONLY from the retrieved excerpts, or returns a NOT_IN_KB
     sentinel which we map to the same refusal (guardrail layer 2)

Routes:
  POST /ask           the JSON contract — question in, grounded answer + sources out
  GET  /health        liveness and knowledge-base size
  GET  /openapi.yaml  the hand-written API contract
  GET  /              Swagger UI over that contract
  GET  /support       the chat UI, built from the separate Vue project in frontend/

Run with:  python app.py
"""

import os
import time
from collections import deque

from flask import Flask, jsonify, request, send_from_directory

import llm
import rag

# The frontend is a separate Vue project (frontend/) that builds into static/.
# Flask's default static handler serves the hashed assets, which is why Vite is
# configured with base='/static/' — same origin, one container, no CORS.
app = Flask(__name__, static_folder="static")

DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
TOP_K = int(os.environ.get("RETRIEVAL_TOP_K", "3"))
THRESHOLD = float(os.environ.get("RETRIEVAL_THRESHOLD", "0.6"))

# /ask spends real API credits, so a public deployment needs some brake. This is
# a per-process, in-memory sliding window — enough for a single-instance demo,
# not a substitute for a real gateway limiter if this ever scaled out.
RATE_LIMIT = int(os.environ.get("RATE_LIMIT_PER_MINUTE", "10"))
_hits = {}

REFUSAL = (
    "Sorry — I can only answer questions covered by Lumen Audio's policy "
    "documentation, and I couldn't find an answer to this one there. "
    "Please contact our support team for help."
)

NOT_IN_KB = "NOT_IN_KB"

SYSTEM_PROMPT = (
    "You are a customer-support assistant for Lumen Audio, a consumer-audio brand. "
    "Answer the customer's question using ONLY the policy excerpts provided in the "
    "user message.\n"
    "Rules:\n"
    f"1. If the excerpts do not contain the information needed to answer, reply with "
    f"exactly {NOT_IN_KB} and nothing else.\n"
    "2. A stated policy scope answers questions about anything outside it: if an excerpt "
    "says a service or condition applies 'only' to certain regions, items, or timeframes, "
    "then for anything else the grounded answer is that it is not offered or covered, "
    f"citing the stated scope. Do not reply {NOT_IN_KB} in that case.\n"
    "3. Never use outside knowledge, never guess, and never invent policy details.\n"
    "4. Be concise (1–3 sentences) and keep concrete numbers, timeframes, and "
    "conditions exactly as stated in the excerpts."
)

DOCUMENTS = rag.load_documents(DATA_DIR)

_index = None


def get_index():
    """Build the in-memory vector index on first use (lazy so tests can mock llm)."""
    global _index
    if _index is None:
        _index = rag.build_index(rag.chunk_documents(DOCUMENTS))
    return _index


def _rate_limited(client):
    """True if this client has already used its allowance for the last minute."""
    if RATE_LIMIT <= 0:
        return False
    now = time.monotonic()
    window = _hits.setdefault(client, deque())
    while window and now - window[0] > 60:
        window.popleft()
    if len(window) >= RATE_LIMIT:
        return True
    window.append(now)
    return False


def _serve_built(page, alternative):
    """Serve a page from the frontend build, or say how to produce it.

    static/ is a build artifact (gitignored), so a fresh clone has nothing to
    serve until the frontend is built. Explaining that beats a bare 404 — and it
    keeps the API, the tests, and `python app.py` usable without Node installed.
    """
    if not os.path.exists(os.path.join(app.static_folder, page)):
        return (
            f"Frontend not built. Run `npm ci && npm run build` in frontend/, "
            f"or {alternative}.",
            200,
            {"Content-Type": "text/plain; charset=utf-8"},
        )
    return send_from_directory(app.static_folder, page)


@app.route("/")
def home():
    """Swagger UI over /openapi.yaml — the service leads with its contract."""
    return _serve_built("index.html", "read openapi.yaml directly")


@app.route("/support")
def support():
    """The Vue chat UI, for exercising /ask without curl."""
    return _serve_built("support.html", "use the API directly at POST /ask")


@app.route("/openapi.yaml")
def openapi():
    """Serve the API contract. Hand-written and version-controlled, not generated."""
    return send_from_directory(
        os.path.dirname(os.path.abspath(__file__)),
        "openapi.yaml",
        mimetype="application/yaml",
    )


@app.route("/health")
def health():
    return jsonify({"ok": True, "documents_loaded": len(DOCUMENTS)})


@app.route("/ask", methods=["POST"])
def ask():
    if _rate_limited(request.remote_addr):
        return jsonify({"error": "Too many questions — try again in a minute."}), 429

    payload = request.get_json(silent=True) or {}
    question = (payload.get("question") or "").strip()
    if not question:
        return jsonify({"error": "send JSON like {\"question\": \"...\"}"}), 400

    hits = rag.retrieve(question, get_index(), k=TOP_K, threshold=THRESHOLD)
    if not hits:
        return jsonify({"answer": REFUSAL, "sources": []})

    context = "\n\n".join(f"[source: {c.source}]\n{c.text}" for _, c in hits)
    user_msg = f"Policy excerpts:\n\n{context}\n\nCustomer question: {question}"
    try:
        answer = llm.complete(SYSTEM_PROMPT, user_msg).strip()
    except llm.LLMError as e:
        return jsonify({"error": f"upstream LLM error: {e}"}), 502

    if NOT_IN_KB in answer:
        return jsonify({"answer": REFUSAL, "sources": []})

    sources = list(dict.fromkeys(c.source for _, c in hits))
    return jsonify({"answer": answer, "sources": sources})


if os.environ.get("WARM_INDEX") == "1":
    get_index()  # under gunicorn --preload: build once in the master, pre-fork

if __name__ == "__main__":
    get_index()  # warm the index before serving
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")))
