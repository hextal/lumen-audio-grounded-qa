"""
Golden-set evaluation for the /ask endpoint.

Usage:
    python evals/run_eval.py                # run the app first; hits it over HTTP
    python evals/run_eval.py --calibrate    # no app/API key needed: prints top-1
                                            # retrieval scores per question so you
                                            # can pick RETRIEVAL_THRESHOLD

Metrics reported:
  - refusal accuracy   : out-of-KB questions that were declined (sources == [])
  - false refusals     : in-KB questions that were wrongly declined
  - citation accuracy  : answered in-KB questions citing the expected source file
  - keyword grounding  : answered in-KB questions containing an expected fact
"""

import argparse
import json
import os
import sys

BASE = os.environ.get("EVAL_BASE", "http://localhost:5000")
HERE = os.path.dirname(os.path.abspath(__file__))


def load_golden():
    with open(os.path.join(HERE, "golden.jsonl"), encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def calibrate(golden):
    """Print top-1 similarity per question, then the in-KB/out-of-KB score gap."""
    sys.path.insert(0, os.path.dirname(HERE))
    import rag

    index = rag.build_index(
        rag.chunk_documents(rag.load_documents(os.path.join(os.path.dirname(HERE), "data")))
    )
    in_kb, out_kb = [], []
    for case in golden:
        hits = rag.retrieve(case["question"], index, k=1, threshold=-1.0)
        score, chunk = hits[0]
        (in_kb if case["expect"] == "answer" else out_kb).append(score)
        tag = "in-KB " if case["expect"] == "answer" else "out-KB"
        print(f"{score:.3f}  [{tag}]  top={chunk.source:<22} {case['question']}")
    print(f"\nin-KB  scores: min={min(in_kb):.3f}  max={max(in_kb):.3f}")
    print(f"out-KB scores: min={min(out_kb):.3f}  max={max(out_kb):.3f}")
    mid = (min(in_kb) + max(out_kb)) / 2
    print(f"suggested RETRIEVAL_THRESHOLD (gap midpoint): {mid:.2f}")


def run(golden):
    import requests

    n_refuse = refuse_ok = false_refusals = 0
    n_answer = cite_ok = keyword_ok = 0
    for case in golden:
        r = requests.post(f"{BASE}/ask", json={"question": case["question"]}, timeout=60)
        r.raise_for_status()
        res = r.json()
        answer, sources = res.get("answer", ""), res.get("sources", [])
        declined = not sources

        if case["expect"] == "refuse":
            n_refuse += 1
            ok = declined
            refuse_ok += ok
            status = "pass" if ok else "LEAK"
        else:
            n_answer += 1
            if declined:
                false_refusals += 1
                status = "FALSE-REFUSAL"
            else:
                cited = case["source"] in sources
                grounded = any(k.lower() in answer.lower() for k in case["keywords"])
                cite_ok += cited
                keyword_ok += grounded
                ok = cited and grounded
                status = "pass" if ok else ("miss-cite" if not cited else "miss-keyword")
        print(f"[{status:>13}] {case['question']}")
        print(f"                sources={sources}  answer={answer[:90]!r}")

    answered = n_answer - false_refusals
    print("\n--- summary ---")
    print(f"refusal accuracy : {refuse_ok}/{n_refuse} out-of-KB questions declined")
    print(f"false refusals   : {false_refusals}/{n_answer} in-KB questions wrongly declined")
    print(f"citation accuracy: {cite_ok}/{answered} answered questions cite expected source")
    print(f"keyword grounding: {keyword_ok}/{answered} answered questions contain expected fact")
    failed = (refuse_ok < n_refuse) or false_refusals or (cite_ok < answered) or (
        keyword_ok < answered
    )
    sys.exit(1 if failed else 0)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--calibrate", action="store_true")
    args = parser.parse_args()
    golden = load_golden()
    calibrate(golden) if args.calibrate else run(golden)


if __name__ == "__main__":
    main()
