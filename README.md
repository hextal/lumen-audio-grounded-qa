# Lumen Audio — grounded Q&A take-home

Thanks for taking the time. This is a short, practical build that mirrors the kind of work
this role does day to day. We care about **working software and clear thinking, not
polish**, and we'll talk through your code and choices together in a follow-up interview.

## Timebox: ~2 hours

Please **cap this at about 2 hours and submit what you have.** We're not expecting it to be
finished or perfect — we're far more interested in what you choose to build first, what you
deliberately leave out, and why. A focused, working slice beats a sprawling, broken one.

## Using AI tools

Use whatever you'd normally use, **including AI coding assistants — that's how we work
here.** The only thing we ask is that you understand what you submit: the interview is built
around walking through your code and reasoning, so anything you can't explain will work
against you, and anything you can explain well will count for you.

## The task

Lumen Audio (a fictional consumer-audio client) wants customer questions answered **only**
from their policy knowledge base — with the source shown, and a graceful refusal when the
answer isn't there.

Build an endpoint that:

1. **Ingests** the policy docs in `data/` (chunk + index however you like — an in-memory
   store is completely fine; you do not need to stand up real infrastructure).
2. Takes a customer question and returns a **grounded answer with a citation** to the
   source article it came from.
3. **Declines rather than guesses** when the question isn't covered by the KB.

### Response contract

So we can run your submission consistently, please have `POST /ask` accept
`{"question": "..."}` and return JSON with these two fields:

```json
{ "answer": "string", "sources": ["refunds.md"] }
```

- `sources` lists the source file(s) the answer came from.
- When you can't answer from the KB, return your refusal in `answer` and an **empty**
  `sources` list. (This is how we check the guardrail.)

## What's provided

- `data/` — the six-article Lumen Audio knowledge base.
- `app.py` — a runnable Flask skeleton with a stubbed `/ask` endpoint and `TODO` markers.
- `llm.py` — a thin wrapper for embeddings + chat completion, configured via environment
  variables. Swap it out if you'd rather use a different provider or approach.
- `smoke_test.py` — a tiny self-check so you can sanity-test your endpoint.
- `Dockerfile` / `docker-compose.yml` — so it runs identically anywhere.
- `DECISIONS.md` — **please fill this in** (see below).

## Running it

**Use your own model and API key** — pick whatever provider you like (OpenAI, Anthropic,
Azure OpenAI, or a local/offline model if you'd rather not use a hosted API at all). Copy
`.env.example` to `.env` and set your config:

```bash
cp .env.example .env
# edit .env with your provider, key, and model names
```

Then either:

```bash
docker compose up --build          # option A: Docker
```
or
```bash
pip install -r requirements.txt    # option B: local Python
python app.py
```

Sanity-check it:

```bash
python smoke_test.py               # hits /health and a couple of example questions
curl -X POST localhost:5000/ask -H 'content-type: application/json' \
  -d '{"question": "How long is the return window?"}'
```

## How to submit

When you're done (or your ~2 hours are up):

1. **Don't fork this repo.** Clone it, then push your solution to a **new public repo under
   your own GitHub account.**
2. **Make sure your repo is public** — confirm by opening its link in a private/incognito
   window while logged out. If you can see it there, so can we.
3. Fill in **`DECISIONS.md`** (in the repo) — it matters as much as the code: your
   assumptions about the (deliberately under-specified) brief, what you prioritised and cut,
   how you'd know it works, and what you'd do with more time or to take it to production.
4. Email your repo link to **andrei.buf@otonomee.com**.

**Timebox:** spend about 2 hours and submit what you have — please return within **5 days**.
Build the slice you'd be proud to defend, and we'll walk through it together in a follow-up
interview.

---

## Implementation notes (submission)

[![ci](https://github.com/hextal/lumen-audio-grounded-qa/actions/workflows/ci.yml/badge.svg)](https://github.com/hextal/lumen-audio-grounded-qa/actions/workflows/ci.yml)

**Architecture** — `data/*.md` is split into title-prefixed paragraph chunks and embedded
**locally** with fastembed (`bge-small-en-v1.5`, ONNX — no API key for retrieval); vectors
live in a numpy matrix and are searched by cosine similarity (`rag.py`). `POST /ask`
(`app.py`) retrieves top-3 chunks with a **two-layer refusal guardrail**: a similarity
threshold gates generation (weak retrieval refuses without an LLM call), then the model —
shown only the retrieved excerpts — must answer from them or return a `NOT_IN_KB` sentinel,
which maps to the refusal contract. Chat goes through any OpenAI-compatible API via
`llm.py` (OpenRouter by default; see `.env.example`). Full reasoning in `DECISIONS.md`.

**Chat UI** — `GET /support` serves a support-desk chat page, built from the separate Vue 3 +
Vite project in `frontend/`, so the endpoint can be used without curl. Answers render with their
citations; a refusal (`sources: []`) renders visibly differently, which makes the guardrail easy
to demo. The JSON contract at `POST /ask` is unchanged — the page is just a client of it.

**API reference** — the contract lives in `openapi.yaml` (OpenAPI 3.0.3, hand-written and
version-controlled rather than generated), served at `GET /openapi.yaml` with Swagger UI over it
at **`GET /`** — the service leads with its contract, and the chat lives at `/support`. Swagger
UI is bundled from npm as a separate Vite entry point, so it works offline with no CDN and chat
visitors never download it. `tests/test_openapi.py` asserts the spec can't drift: every
documented path and method must exist on the app, every JSON route must be documented, and the
refusal contract must stay documented as `sources: []`.

**Rate limiting** — `/ask` spends real API credits, so it's capped at
`RATE_LIMIT_PER_MINUTE` (default 10) per IP via an in-memory sliding window, returning 429
over the limit. Per-process and single-instance only; a real deployment would push this to a
gateway.

Extra commands beyond the ones above:

```bash
pip install -r requirements-dev.txt
pytest                              # unit tests — LLM fully mocked, no key needed
ruff check .                        # lint (also run in CI)
python evals/run_eval.py            # golden-set eval against the running app
python evals/run_eval.py --calibrate  # retrieval-score distribution, no key needed
```

### Deploying it

The container runs gunicorn (not the Flask dev server) and honours `$PORT`, so it deploys as-is
to any Docker host. `render.yaml` is a Render blueprint for the no-CLI path: point Render at this
repo and it prompts for `LLM_API_KEY`, storing it as a secret.

Releases are gated by CI. Render's own auto-deploy is disabled (`autoDeploy: false`); instead the
`deploy` job in `.github/workflows/ci.yml` pings a Render deploy hook — held in the
`RENDER_DEPLOY_HOOK` repo secret — and only after lint, unit tests and the Docker build have all
passed on `main`. A red build cannot reach the public URL.

Once deployed, the same checks run against it:

```bash
SMOKE_BASE=https://<service>.onrender.com python smoke_test.py
```

**Note on the free tier:** the instance sleeps after 15 minutes idle, so the first request after
a quiet period takes roughly a minute to wake and rebuild the index. That's the platform, not the
app — subsequent requests are fast.
