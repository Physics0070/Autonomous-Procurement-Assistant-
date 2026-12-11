"""HSN with the model, re-measured on the team's 750-item labelled set now that the shortlist is BM25.

The 94% figure (20 Nov) was on 100 random items with the older TF-IDF shortlist; its sample was not saved. This draws
a fixed random sample (seed 7) and runs the app's own classify_hsn with the configured "hsn" model chain.
Labelled examples are switched off: the example pool is this same 750-item set, so a fallback would find the item
itself. Every item's method is recorded, so model answers and fallbacks are reported apart.

Usage (from backend/):  python -m ml.experiments.hsn_llm_750 [n_items]
"""
from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from app.integrations.ai.factory import get_ai_provider
from ml.hsn import EVAL_PACE_SECONDS, LABELLED_PATH, SHORTLIST_SIZE, HsnIndex, classify_hsn

RESULTS = Path(__file__).resolve().parent / "results" / "hsn_llm_750.json"


def wilson(k: int, n: int) -> list[float]:
    if n == 0:
        return [0.0, 0.0]
    p, z = k / n, 1.96
    centre, half = (p + z * z / (2 * n)) / (1 + z * z / n), z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [round(centre - half, 4), round(centre + half, 4)]


async def main(n: int) -> int:
    labelled = pd.read_csv(LABELLED_PATH, dtype={"heading": str})
    labelled["heading"] = labelled["heading"].str.zfill(4)
    sample = labelled.sample(n=n, random_state=7)
    index, provider = HsnIndex.load(), get_ai_provider("hsn")
    rows = []
    for k, (item, truth, category) in enumerate(zip(sample["item"], sample["heading"], sample["category"]), 1):
        result = await classify_hsn(item, provider, index=index, examples=False)
        shortlist = [s["heading"] for s in index.suggest(item, k=SHORTLIST_SIZE)]
        rows.append({"item": item, "truth": truth, "category": category, "predicted": result["heading"],
                     "method": result["method"], "correct": result["heading"] == truth,
                     "text_top1": shortlist[0] == truth, "shortlisted": truth in shortlist,
                     "note": result.get("note", "")[:160]})
        if k % 25 == 0:
            done = pd.DataFrame(rows)
            print(f"{k}/{n} top-1 {done['correct'].mean():.1%} model-answered {(done['method'] == 'llm').mean():.0%}",
                  flush=True)
        await asyncio.sleep(EVAL_PACE_SECONDS)
    frame = pd.DataFrame(rows)
    by_model = frame[frame["method"] == "llm"]
    report = {
        "items": n, "sample_seed": 7, "methods": frame["method"].value_counts().to_dict(),
        "top1_all": round(float(frame["correct"].mean()), 4),
        "top1_all_ci95": wilson(int(frame["correct"].sum()), n),
        "top1_model_answered": round(float(by_model["correct"].mean()), 4) if len(by_model) else None,
        "top1_model_answered_ci95": wilson(int(by_model["correct"].sum()), len(by_model)),
        "text_only_top1_same_items": round(float(frame["text_top1"].mean()), 4),
        "shortlist_recall": round(float(frame["shortlisted"].mean()), 4),
        "model_right_when_truth_shortlisted": round(float(by_model[by_model["shortlisted"]]["correct"].mean()), 4)
        if len(by_model) else None,
        "by_category": frame.groupby("category")["correct"].agg(["mean", "size"]).round(3).to_dict("index"),
        "misses": frame[~frame["correct"]][["item", "truth", "predicted", "method", "note"]].to_dict("records"),
    }
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    RESULTS.write_text(json.dumps(report, indent=2))
    print(json.dumps({k: v for k, v in report.items() if k not in ("misses", "by_category")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 150)))
