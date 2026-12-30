"""Run 10 questions through the secured pipeline and report latency and token usage per question.

With LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY / LANGFUSE_HOST set, every question is also sent to
Langfuse as one trace (rails → planner → retriever → responder → groundedness judge).

Usage (from the project folder):  python -m eval.trace_run
Writes eval/trace_costs.csv. Cost columns:
  - actual:   ₹0 / $0 when the model runs locally on Ollama
  - estimate: the same tokens priced at PRICE_IN / PRICE_OUT (USD per 1M tokens, env vars)
"""
from __future__ import annotations

import csv
import json
import os
import time
import warnings
from pathlib import Path

from langchain_core.callbacks import UsageMetadataCallbackHandler

warnings.filterwarnings("ignore")
HERE = Path(__file__).parent
IDS = ["s01", "s04", "s08", "s12", "m01", "m02", "m07", "m10", "r01", "r03"]   # 4 simple, 4 multi-step, 2 refuse


def main():
    from app import tracing
    from app.api import get_service

    price_in = float(os.getenv("PRICE_IN", "0.50"))
    price_out = float(os.getenv("PRICE_OUT", "3.00"))
    questions = {q["id"]: q for q in map(json.loads, (HERE / "questions.jsonl").read_text().splitlines())}
    svc = get_service()
    rows = []
    for qid in IDS:
        q = questions[qid]
        usage = UsageMetadataCallbackHandler()
        t0 = time.perf_counter()
        res = svc.ask(q["question"], user="trace-run", callbacks=[usage])
        secs = time.perf_counter() - t0
        tin = sum(u.get("input_tokens", 0) for u in usage.usage_metadata.values())
        tout = sum(u.get("output_tokens", 0) for u in usage.usage_metadata.values())
        rows.append({"id": qid, "type": q["type"], "latency_s": round(secs, 1),
                     "input_tokens": tin, "output_tokens": tout,
                     "est_cost_usd": round((tin * price_in + tout * price_out) / 1e6, 5),
                     "blocked": res.get("blocked"), "grounded": res.get("grounded"),
                     "answer": res["answer"][:120]})
        print(f"{qid}: {secs:5.1f}s  in={tin:5d} out={tout:4d}  {res['answer'][:70]!r}", flush=True)
    tracing.flush()
    with open(HERE / "trace_costs.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    answered = [r for r in rows if not r["blocked"]]
    print(json.dumps({
        "questions": len(rows), "langfuse": tracing.enabled(),
        "avg_latency_s (model calls)": round(sum(r["latency_s"] for r in answered) / len(answered), 1),
        "avg_tokens_in": round(sum(r["input_tokens"] for r in answered) / len(answered)),
        "avg_tokens_out": round(sum(r["output_tokens"] for r in answered) / len(answered)),
        "avg_est_cost_usd": round(sum(r["est_cost_usd"] for r in answered) / len(answered), 5),
        "price_per_1M_usd": {"in": price_in, "out": price_out},
    }, indent=2))


if __name__ == "__main__":
    main()
