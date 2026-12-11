"""Phase 4 (Dec 2026): does adding BM25 to the TF-IDF heading matcher improve the shortlist?

Variants: the current char+word TF-IDF ranking, a BM25 ranking over the same heading documents, and
reciprocal-rank fusion (RRF) of the two. The variant and its RRF constant are chosen on the 29 dev items
only; the 85 test items and the team's 750 labelled items are then scored once.

Dense embeddings (bge-small / e5-small) were planned as an optional third ranker. No embedding model is
installed and fetching one means downloading model files, so they are not part of this run.

Usage (from backend/):  python -m ml.experiments.hsn_hybrid
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from ml.hsn import BENCHMARK_PATH, LABELLED_PATH, HsnIndex, normalize_item

RESULTS = Path(__file__).resolve().parent / "results" / "hsn_hybrid.json"
RRF_CHOICES = [10, 30, 60]            # tuned on dev only
CUTS = [1, 3, 5, 10, 30]


def _ranks(scores: np.ndarray) -> np.ndarray:
    order = np.argsort(-scores, kind="stable")
    ranks = np.empty(len(scores), dtype=float)
    ranks[order] = np.arange(1, len(scores) + 1)
    return ranks


class Rankers:
    def __init__(self):
        self.index = HsnIndex.load()

    def ranking(self, item: str, variant: str, k: int = 60) -> list[str]:
        if variant in ("tfidf", "bm25"):        # exactly what HsnIndex.suggest ships
            return [s["heading"] for s in self.index.suggest(item, k=max(CUTS), ranker=variant)]
        cosine = self.index.similarity(item)
        bm25 = self.index.bm25.scores(normalize_item(item))
        scores = 1 / (k + _ranks(cosine)) + 1 / (k + _ranks(bm25))
        return [self.index.headings[i] for i in np.argsort(-scores, kind="stable")[:max(CUTS)]]


def hits_at_1(rankers: Rankers, items, truths, variant: str, k: int = 60) -> np.ndarray:
    return np.array([rankers.ranking(i, variant, k)[0] == t for i, t in zip(items, truths)], dtype=float)


def score(rankers: Rankers, items, truths, variant: str, k: int = 60) -> dict:
    hits = {c: 0 for c in CUTS}
    started = time.perf_counter()
    for item, truth in zip(items, truths):
        ranked = rankers.ranking(item, variant, k)
        for c in CUTS:
            hits[c] += truth in ranked[:c]
    elapsed = time.perf_counter() - started
    n = len(items)
    return {"items": n, **{f"at{c}": round(hits[c] / n, 4) for c in CUTS},
            "ms_per_item": round(1000 * elapsed / max(n, 1), 2)}


def paired_ci(a: np.ndarray, b: np.ndarray, resamples: int = 1000, seed: int = 7) -> list[float]:
    """95% bootstrap interval of mean(b - a) over the same items."""
    rng = np.random.default_rng(seed)
    diff = b - a
    means = [diff[rng.integers(0, len(diff), len(diff))].mean() for _ in range(resamples)]
    return [round(float(np.percentile(means, 2.5)), 4), round(float(np.percentile(means, 97.5)), 4)]


def main() -> int:
    rankers = Rankers()
    bench = pd.read_csv(BENCHMARK_PATH, dtype=str)
    dev, test = bench[bench["split"] == "dev"], bench[bench["split"] == "test"]
    labelled = pd.read_csv(LABELLED_PATH, dtype={"heading": str})
    labelled["heading"] = labelled["heading"].str.zfill(4)

    variants = [("tfidf", 60), ("bm25", 60)] + [("rrf", k) for k in RRF_CHOICES]
    dev_scores = {f"{v}" if v != "rrf" else f"rrf{k}": score(rankers, dev["item"], dev["heading"], v, k)
                  for v, k in variants}
    # Choice on dev: best shortlist recall@30 (what the model stage needs), then top-1, then simpler variant.
    simplicity = {name: i for i, name in enumerate(dev_scores)}
    chosen = max(dev_scores, key=lambda n: (dev_scores[n]["at30"], dev_scores[n]["at1"], -simplicity[n]))

    def run(name):
        v, k = ("rrf", int(name[3:])) if name.startswith("rrf") else (name, 60)
        return {"test_85": score(rankers, test["item"], test["heading"], v, k),
                "labelled_750": score(rankers, labelled["item"], labelled["heading"], v, k)}

    report = {"dev_29": dev_scores, "chosen_on_dev": chosen,
              "held_out": {name: run(name) for name in dict.fromkeys(["tfidf", "bm25", chosen])},
              "top1_gain_ci95_vs_tfidf": {}}
    for label, frame in [("test_85", test), ("labelled_750", labelled)]:
        a = hits_at_1(rankers, frame["item"], frame["heading"], "tfidf")
        b = hits_at_1(rankers, frame["item"], frame["heading"], "bm25")
        report["top1_gain_ci95_vs_tfidf"][label] = {"gain": round(float((b - a).mean()), 4),
                                                    "ci95": paired_ci(a, b),
                                                    "fixed": int(((b == 1) & (a == 0)).sum()),
                                                    "broken": int(((b == 0) & (a == 1)).sum())}
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    RESULTS.write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
