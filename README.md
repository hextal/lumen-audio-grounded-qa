# Lumen Audio — grounded policy Q&A

[![ci](https://github.com/hextal/lumen-audio-grounded-qa/actions/workflows/ci.yml/badge.svg)](https://github.com/hextal/lumen-audio-grounded-qa/actions/workflows/ci.yml)

A small RAG service that answers customer questions **only** from Lumen Audio's policy
knowledge base (`data/*.md`), cites the source article it answered from, and refuses
gracefully when the answer isn't in the KB. Built for a take-home assessment (the original
brief is preserved [at the bottom](#the-original-assessment-brief)); design reasoning lives
in [`DECISIONS.md`](DECISIONS.md).

**Live demo:** https://lumen-qa.onrender.com (free tier — the first request after an idle
period takes ~a minute to wake).

## What's where

| URL | What it is |
|---|---|
| `GET /` | **Swagger UI** over the API contract ([`openapi.yaml`](openapi.yaml)) |
| `GET /support` | **Chat UI** (Vue) — ask questions, see answers with citations; refusals render distinctly |
| `POST /ask` | The JSON API: `{"question": "..."}` → `{"answer": "...", "sources": ["refunds.md"]}` |
| `GET /health` | Liveness + number of KB documents loaded |
| `GET /openapi.yaml` | The raw OpenAPI 3.0.3 spec (hand-written, version-controlled) |

A refusal returns the refusal text in `answer` with an **empty** `sources` list.

## Running it locally

You need an API key for any OpenAI-compatible chat API (OpenRouter by default; OpenAI,
Azure OpenAI, vLLM etc. all work by changing `LLM_API_BASE`). Embeddings run **locally**
via fastembed — no key needed for retrieval.

```bash
cp .env.example .env   # then set LLM_API_KEY (and provider/model if not OpenRouter)
```

### Option A — Docker (recommended: builds everything, including the UI)

```bash
docker compose up --build
```

Then open http://localhost:5000 (Swagger UI) or http://localhost:5000/support (chat).

### Option B — local Python

```bash
pip install -r requirements.txt
python app.py
```

The API, tests, and smoke test all work with Python alone. The two web pages are built
from the separate Vue project in `frontend/` into `static/` (gitignored), so to serve
them from Flask you need Node once:

```bash
cd frontend
npm ci && npm run build   # outputs to ../static, then restart isn't needed — just reload
```

For frontend development with hot reload, run Flask and Vite side by side:

```bash
python app.py             # terminal 1 — API on :5000
cd frontend && npm run dev # terminal 2 — UI on :5173, proxies /ask etc. to :5000
```

### Try it

```bash
python smoke_test.py      # hits /health + a grounded and an out-of-KB question
curl -X POST localhost:5000/ask -H 'content-type: application/json' \
  -d '{"question": "How long is the return window?"}'
```

## Tests, lint, and evals

```bash
pip install -r requirements-dev.txt
pytest                                # 11 unit tests — LLM fully mocked, no key needed
ruff check .                          # lint (also run in CI)
python evals/run_eval.py              # 18-question golden-set eval against a running app
python evals/run_eval.py --calibrate  # retrieval-score distribution, no key needed
```

Latest eval result: 6/6 out-of-KB questions refused, 0 false refusals, 12/12 correct
citations, 12/12 keyword-grounded.

## How it works

1. `data/*.md` is split into title-prefixed paragraph chunks and embedded locally with
   fastembed (`bge-small-en-v1.5`, ONNX). Vectors live in a numpy matrix searched by
   cosine similarity (`rag.py`) — no vector DB, deliberately, at 6 documents.
2. `POST /ask` retrieves the top-3 chunks with a **two-layer refusal guardrail**:
   - **Layer 1:** a similarity threshold (`RETRIEVAL_THRESHOLD`, calibrated at 0.6) gates
     generation — weak retrieval refuses without spending an LLM call.
   - **Layer 2:** the model sees only the retrieved excerpts and must either answer from
     them or return a `NOT_IN_KB` sentinel, which maps to the same refusal contract.
3. Chat completions go through any OpenAI-compatible API via `llm.py`.

`/ask` is rate-limited to `RATE_LIMIT_PER_MINUTE` (default 10) per IP via an in-memory
sliding window (429 over the limit) — per-process only; a real deployment would use a
gateway limiter.

Configuration is all environment variables — see [`.env.example`](.env.example), plus
`RETRIEVAL_TOP_K` and `RATE_LIMIT_PER_MINUTE`.

## Repo layout

```
app.py            Flask app: routes, guardrail orchestration, rate limiting
rag.py            chunking, local embeddings index, cosine retrieval
llm.py            OpenAI-compatible chat client + local embedding wrapper
openapi.yaml      the API contract (source of truth; tests assert it can't drift)
frontend/         Vue 3 + Vite project → builds Swagger UI (/) and chat (/support) into static/
data/             the six-article policy knowledge base
evals/            golden-set eval harness + threshold calibration
tests/            unit tests (API, retrieval, OpenAPI/app consistency)
DECISIONS.md      assumptions, trade-offs, and what got cut — read this
```

## Deployment

The container runs gunicorn (single worker + threads, so only one copy of the ~100MB ONNX
model lives in memory) and honours `$PORT`, so it deploys as-is to any Docker host.
[`render.yaml`](render.yaml) is a Render blueprint: point Render at this repo and it
prompts for `LLM_API_KEY` as a secret.

Deploys are **gated by CI**: Render's auto-deploy is off, and the `deploy` job in
[`.github/workflows/ci.yml`](.github/workflows/ci.yml) pings a Render deploy hook (repo
secret `RENDER_DEPLOY_HOOK`) only after lint, unit tests, and the Docker build pass on
`main`. A red build cannot reach the public URL.

Verify a deployment with the same smoke test:

```bash
SMOKE_BASE=https://lumen-qa.onrender.com python smoke_test.py
```

---

<details>
<summary><h2>The original assessment brief</h2></summary>

Thanks for taking the time. This is a short, practical build that mirrors the kind of work
this role does day to day. We care about **working software and clear thinking, not
polish**, and we'll talk through your code and choices together in a follow-up interview.

### Timebox: ~2 hours

Please **cap this at about 2 hours and submit what you have.** We're not expecting it to be
finished or perfect — we're far more interested in what you choose to build first, what you
deliberately leave out, and why. A focused, working slice beats a sprawling, broken one.

### Using AI tools

Use whatever you'd normally use, **including AI coding assistants — that's how we work
here.** The only thing we ask is that you understand what you submit: the interview is built
around walking through your code and reasoning, so anything you can't explain will work
against you, and anything you can explain well will count for you.

### The task

Lumen Audio (a fictional consumer-audio client) wants customer questions answered **only**
from their policy knowledge base — with the source shown, and a graceful refusal when the
answer isn't there.

Build an endpoint that:

1. **Ingests** the policy docs in `data/` (chunk + index however you like — an in-memory
   store is completely fine; you do not need to stand up real infrastructure).
2. Takes a customer question and returns a **grounded answer with a citation** to the
   source article it came from.
3. **Declines rather than guesses** when the question isn't covered by the KB.

#### Response contract

So we can run your submission consistently, please have `POST /ask` accept
`{"question": "..."}` and return JSON with these two fields:

```json
{ "answer": "string", "sources": ["refunds.md"] }
```

- `sources` lists the source file(s) the answer came from.
- When you can't answer from the KB, return your refusal in `answer` and an **empty**
  `sources` list. (This is how we check the guardrail.)

#### What's provided

- `data/` — the six-article Lumen Audio knowledge base.
- `app.py` — a runnable Flask skeleton with a stubbed `/ask` endpoint and `TODO` markers.
- `llm.py` — a thin wrapper for embeddings + chat completion, configured via environment
  variables. Swap it out if you'd rather use a different provider or approach.
- `smoke_test.py` — a tiny self-check so you can sanity-test your endpoint.
- `Dockerfile` / `docker-compose.yml` — so it runs identically anywhere.
- `DECISIONS.md` — **please fill this in**: your assumptions about the (deliberately
  under-specified) brief, what you prioritised and cut, how you'd know it works, and what
  you'd do with more time or to take it to production.

</details>
