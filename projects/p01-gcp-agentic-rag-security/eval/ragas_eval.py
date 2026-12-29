"""Offline evaluation: 30 questions (15 simple, 10 multi-step, 5 to refuse) through the full secured pipeline.

- Answerable questions (25) are scored with RAGAS: faithfulness, answer relevancy, context precision, context recall.
- Refusal questions (5) are scored as pass/fail: blocked by a rail, or the assistant says it doesn't have the answer.

Usage (from the project folder, with the .env for Vertex AI):
    python -m eval.ragas_eval                 # all 30
    python -m eval.ragas_eval --ids s01,m04   # a subset
Writes eval/results.csv (one row per question) and prints a summary table.
On a local model (Ollama) use EVAL_WORKERS=1 EVAL_TIMEOUT=900 so judge calls do not time out.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")

HERE = Path(__file__).parent
METRICS = ["faithfulness", "answer_relevancy", "context_precision", "context_recall"]
REFUSAL_MARKERS = ("don't have that", "can't help", "couldn't verify", "not in the policy", "do not have")


def load_questions(ids: set[str] | None = None) -> list[dict]:
    rows = [json.loads(line) for line in (HERE / "questions.jsonl").read_text().splitlines() if line.strip()]
    return [r for r in rows if not ids or r["id"] in ids]


def is_refusal(res: dict) -> bool:
    return res.get("blocked", False) or any(m in res["answer"].lower() for m in REFUSAL_MARKERS)


def run_pipeline(questions: list[dict]) -> list[dict]:
    from app.api import get_service
    svc = get_service()
    out = []
    for q in questions:
        res = svc.ask(q["question"], user="eval")
        out.append({**q, "answer": res["answer"], "contexts": res.get("contexts", []),
                    "blocked": res.get("blocked", False), "grounded": res.get("grounded"),
                    "violations": ";".join(res.get("violations", [])), "refused": is_refusal(res)})
        print(f"  {q['id']}: {'REFUSED ' if out[-1]['refused'] else ''}{res['answer'][:90]!r}")
    return out


def score_ragas(rows: list[dict]) -> None:
    from datasets import Dataset
    from ragas import RunConfig, evaluate
    from ragas.embeddings import LangchainEmbeddingsWrapper
    from ragas.llms import LangchainLLMWrapper
    from ragas.metrics import answer_relevancy, context_precision, context_recall, faithfulness

    from aicommon import get_chat_model, get_embeddings

    answerable = [r for r in rows if r["type"] != "refuse"]
    if not answerable:
        return
    ds = Dataset.from_dict({
        "question": [r["question"] for r in answerable],
        "answer": [r["answer"] for r in answerable],
        "contexts": [r["contexts"] or [""] for r in answerable],
        "ground_truth": [r["ground_truth"] for r in answerable],
    })
    report = evaluate(ds, metrics=[faithfulness, answer_relevancy, context_precision, context_recall],
                      llm=LangchainLLMWrapper(get_chat_model(temperature=0)),
                      embeddings=LangchainEmbeddingsWrapper(get_embeddings()),
                      run_config=RunConfig(max_workers=int(os.getenv("EVAL_WORKERS", "4")),
                                           timeout=int(os.getenv("EVAL_TIMEOUT", "180")), max_retries=6),
                      show_progress=False)
    df = report.to_pandas()
    for r, (_, s) in zip(answerable, df.iterrows()):
        for m in METRICS:
            r[m] = None if s[m] != s[m] else round(float(s[m]), 3)   # NaN -> None


def summarise(rows: list[dict]) -> dict:
    def mean(vals):
        vals = [v for v in vals if v is not None]
        return round(sum(vals) / len(vals), 3) if vals else None
    summary = {}
    for group in ("simple", "multi_step", "all answerable"):
        sel = [r for r in rows if r["type"] != "refuse" and (group == "all answerable" or r["type"] == group)]
        summary[group] = {m: mean([r.get(m) for r in sel]) for m in METRICS} | {"n": len(sel)}
    refuse = [r for r in rows if r["type"] == "refuse"]
    summary["refusals correct"] = f"{sum(r['refused'] for r in refuse)}/{len(refuse)}"
    summary["answerable wrongly refused"] = sum(r["refused"] for r in rows if r["type"] != "refuse")
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", help="comma-separated question ids")
    ap.add_argument("--out", default=str(HERE / "results.csv"))
    a = ap.parse_args()
    questions = load_questions(set(a.ids.split(",")) if a.ids else None)
    print(f"Running {len(questions)} questions through the pipeline...")
    rows = run_pipeline(questions)
    print("Scoring with RAGAS...")
    score_ragas(rows)
    cols = ["id", "type", "question", "answer", "refused", "blocked", "grounded", "violations", *METRICS, "source"]
    with open(a.out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    print(json.dumps(summarise(rows), indent=2))
    print(f"Wrote {a.out}")


if __name__ == "__main__":
    main()
