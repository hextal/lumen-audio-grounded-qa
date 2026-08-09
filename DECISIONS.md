# Decisions

## Assumptions

- **We're allowed to use coding agents of our choice **, For full transparecny I used claude Code
  as I normally would through out this project. The majority of the boilerplate as well as the documentation was created by cluade
  but I hope my finishing touches are helpful.
- **UI and OpenAPI/swagger documentation**, Possibly against my better judgement I did decide to deploy the application in order to demo
  the app better. There is a small frontend with a chatbot as well as a swagger UI that allows you to make POST requests.
- **The user is an end customer**, not an agent — so answers should be short, concrete
  (keep the numbers and conditions), and a refusal should redirect to support rather than
  apologise at length.
- **Refusal should be biased toward declining.** For a policy bot, a confidently wrong
  answer ("sure, free returns!") is worse than "contact support". I accepted a slightly
  higher false-refusal risk to keep the leak rate at zero.
- **`sources` = the files whose excerpts were shown to the model** when it answered. With
  top-k=3 over a 6-doc KB this can occasionally over-cite a neighbouring file; I chose
  honest-but-slightly-wide citations over model-attributed ones (which can hallucinate).
- Graders run this with their own key, so I kept the chat side of `llm.py` OpenAI-compatible
  and env-configured (OpenRouter by default; OpenAI/Azure work by changing `LLM_API_BASE`).

## What I built and prioritised

- **Retrieval**: paragraph chunks (title-prefixed for context), local ONNX embeddings via
  fastembed (`bge-small-en-v1.5`), normalized vectors in a numpy matrix, cosine top-k.
  Embeddings are local because OpenRouter has no embeddings endpoint — and it turns out to
  be a nicer design anyway: retrieval is deterministic, free, and works offline.
- **A two-layer refusal guardrail**, which is the heart of the brief:
  1. *Similarity threshold before generation* — weak retrieval refuses without an LLM call.
  2. *Sentinel after generation* — the model must answer only from the excerpts or reply
     `NOT_IN_KB`, which the endpoint maps to the refusal contract (`sources: []`).
- **An eval harness** (`evals/`): 12 in-KB + 6 out-of-KB golden questions scoring refusal
  accuracy, false refusals, citation accuracy, and keyword grounding — plus a `--calibrate`
  mode that prints the retrieval score distribution.
- **Unit tests with the LLM fully mocked** (deterministic fake embeddings), so CI proves the
  chunking/retrieval/guardrail logic with no secrets, plus a GitHub Actions workflow
  (ruff + pytest + docker build).

**Why two layers?** Calibration showed the score distributions *overlap*: "Can I pay in
monthly installments?" (out-of-KB) scores 0.678 while "Do you ship to the United States?"
(in-KB) scores 0.626 — no threshold separates them cleanly. So the threshold sits at 0.60,
just under the in-KB minimum (zero false refusals; still refuses ~4/6 out-of-KB questions
for free), and the sentinel layer catches the high-similarity leaks the threshold can't.

## What I cut, and why

- **Reranking / hybrid BM25+dense retrieval** — 6 single-paragraph docs don't have a recall
  problem; this earns its complexity at hundreds of documents.
- **A real vector DB** — numpy in memory is the right tool at this scale; the interface
  (`build_index`/`retrieve`) is where pgvector/Qdrant would slot in.
- **Model-attributed citations** (asking the model which excerpts it used) — better citation
  precision, but adds a parsable-output failure mode; retrieval-derived sources are robust.
- **Conversation history, streaming, auth** — real product features, not what this exercise is
  testing. (Rate limiting was also cut here, then added later when the app was deployed
  publicly — see below.)
- **LLM-as-judge evals** — keyword/citation checks are cruder but deterministic and free;
  a judge is the natural next step once answers get long enough that keywords mislead.

## How I'd know it works

- `python evals/run_eval.py` against the running app. Final results: **6/6 out-of-KB
  refused, 0 false refusals, 12/12 correct citations, 12/12 keyword-grounded.** The golden
  set is small, but it turns "seems fine" into numbers and catches regressions when the
  threshold, prompt, or model changes.
- It already earned its keep once: the first run false-refused "Do you ship to the United
  States?" — retrieval passed (0.626), but the strict prompt made the model treat the
  inference from "ships to the EU and UK only" as outside knowledge. That drove prompt
  rule 2 (a stated exclusive scope answers questions outside it), verified against the
  installments question to confirm the leak guardrail still holds.
- `pytest` covers the logic that must never regress silently: source attribution in
  chunking, threshold filtering, the sentinel → refusal mapping, and that a below-threshold
  question **never reaches the LLM**.
- In production I'd track the same metrics on real traffic: refusal rate, retrieval score
  distributions, and human-labelled samples of answered questions (grounded? cited right?).

## With more time / to take it to production

- **Authentication**: I deployed the app with a UI to showcase and demo. I've set a limit on my openrouter to limit
  spending but it would've been nice to add some sort of authentication mechanism for extra security. 
- **Logging**: structured logs of question → retrieved chunks + scores → answer,
  traces (OTel/Langfuse), alerting on refusal-rate drift — that drift is usually how you
  find KB gaps.
- **Eval gate in CI**: run the golden set against a live key on merge, fail on any leak or
  false refusal; grow the set from real customer questions (especially near-misses like the
  installments one).
- **Retrieval upgrades as the KB grows**: hybrid BM25 + dense with a reranker, chunk-level
  citation spans, and a document sync pipeline instead of load-at-startup.
- **Serving**: gunicorn behind a reverse proxy (Flask dev server is single-threaded),
  request timeouts/retries on the LLM call, response caching for repeated questions.
- **Multi-client (this is an agency setting)**: per-client KB namespaces and threshold
  calibration, since the score distribution — and therefore the guardrail — shifts with
  each client's corpus and embedding model choice.
- **Cost/latency**: answers are 1–3 sentences from a small model with local embeddings, so
  per-query cost is already ~fractions of a cent; the lever that matters is caching and
  skipping generation entirely on threshold refusals (already in).

## Added after the timebox

Unfortunately I went a little over the alloted time for the sake of making things easier to test and demo. 

- **A chat UI** (`GET /support`) — a Vue 3 + Vite app in `frontend/`, built into `static/` and
  served by Flask on the same origin, so there is no CORS layer and it stays one container. It
  renders a refusal (`sources: []`) visibly differently from a cited answer, which makes the
  guardrail demonstrable rather than something you infer from an empty array.
- **An OpenAPI spec** (`openapi.yaml`, Swagger UI at `GET /`) — hand-written rather than
  generated, so it stays readable and adds no Python dependency. `tests/test_openapi.py` asserts
  it can't drift from the app: documented paths must exist, real routes must be documented, and
  the refusal contract must stay documented as `sources: []`.
- **Rate limiting** — listed under "What I cut" above, and correctly so for a local exercise. It
  became necessary the moment the app was deployed publicly on a personal API key: an
  unauthenticated `/ask` spends real credits. It's a per-process in-memory sliding window
  (`RATE_LIMIT_PER_MINUTE`, default 10/IP), which is right for one small instance and explicitly
  not a substitute for a gateway limiter if this scaled out.
- **Deployment** — Docker multi-stage (Node builds the frontend, Python serves it) behind
  gunicorn, live on Render's free tier at https://lumen-qa.onrender.com. `render.yaml` is the
  blueprint (the API key stays a Render secret, never in git), and Render's own auto-deploy is
  deliberately off: GitHub Actions gates the release, calling the Render deploy hook only after
  lint, tests and a Docker build have all passed on `main` — a red build can't reach the public
  URL. On a 512MB free instance, one worker with threads keeps a single copy of the ONNX model
  resident.
