"""Candidate F, recalibrated: does the v3 random forest pass the acceptance gate with the champion's calibration?

Candidate F (ledger row 9) ranked better than the shipped model (test PR-AUC 0.391 vs 0.334) but was calibrated on
time-ordered folds, which made its probabilities too high (ECE 0.083 vs 0.024) and its threshold flag almost every
order. Here the same features and model get the shipped model's recipe: probabilities calibrated by shuffled
cross-validation on the training years, alert thresholds per segment from the same training scores.

Rule, fixed before the run (docs/ML_IMPROVEMENT_PLAN.md section 5), on the mean of seeds 42, 117 and 2026:
  1. validation: the training-years cross-validated PR-AUC of the calibrated model is higher than the champion's;
  2. test 2014-15: ROC-AUC no lower than champion - 0.01, ECE no higher than champion + 0.005,
     scoring time per order no more than +20%.
Anything else keeps the champion. ECE uses ten equal-width bins, computed the same way for both models.

Usage (from backend/):  python -m ml.experiments.recalibrate_f
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score

from ml.features import build_training_frame
from ml.scms import load_scms, scms_orders
from ml.train_reliability import EXTERNAL_FULFILMENT, train_and_evaluate

RESULTS = Path(__file__).resolve().parent / "results" / "recalibrate_f.json"
SEEDS = [42, 117, 2026]
CONFIGS = {
    "champion (v1, shuffled-CV calibration, segment budgets)": dict(feature_set="v1"),
    "F recalibrated (v3, shuffled-CV calibration, segment budgets)": dict(feature_set="v3"),
}


def ece(y, p, bins=10) -> float:
    edges = np.linspace(0, 1, bins + 1)
    which = np.clip(np.digitize(p, edges[1:-1]), 0, bins - 1)
    return float(sum(abs(p[which == b].mean() - y[which == b].mean()) * (which == b).mean()
                     for b in range(bins) if (which == b).any()))


def delta_ci(y, a, b, metric, n=1000, seed=7):
    rng, out = np.random.default_rng(seed), []
    for _ in range(n):
        i = rng.integers(0, len(y), len(y))
        if y[i].min() != y[i].max():
            out.append(metric(y[i], b[i]) - metric(y[i], a[i]))
    return [round(float(np.percentile(out, 2.5)), 4), round(float(np.percentile(out, 97.5)), 4)]


def main() -> int:
    orders = scms_orders(load_scms())
    frame = build_training_frame(orders)
    test = frame[frame["scheduled_date"].dt.year > 2013]
    y = test["late"].to_numpy(int)
    external = (test["fulfil_via"] == EXTERNAL_FULFILMENT).to_numpy()
    runs, scores = {name: [] for name in CONFIGS}, {}
    for seed in SEEDS:
        for name, kwargs in CONFIGS.items():
            result = train_and_evaluate(orders, random_state=seed, cv_scheme="shuffled", model_name="random_forest",
                                        segment_budget=True, **kwargs)
            meta, x = result.metadata, test[result.metadata["feature_columns"]]
            result.pipeline.predict_proba(x.iloc[:50])  # warm-up
            start = time.perf_counter()
            for _ in range(3):
                p = result.pipeline.predict_proba(x)[:, 1]
            ms_per_order = 1000 * (time.perf_counter() - start) / (3 * len(x))
            scores[(name, seed)] = p
            t = meta["test"]
            runs[name].append({
                "seed": seed, "validation_pr_auc": round(meta["cv_calibrated_pr_auc"], 4),
                "roc_auc": round(roc_auc_score(y, p), 4), "pr_auc": round(average_precision_score(y, p), 4),
                "ece": round(ece(y, p), 4), "brier": round(brier_score_loss(y, p), 4),
                "precision": round(t["precision_late"], 4), "recall": round(t["recall_late"], 4),
                "external_recall": round(t["external_vendors"]["recall_late"], 4),
                "external_late_caught": f"{round(t['external_vendors']['recall_late'] * int(y[external].sum()))}/"
                                        f"{int(y[external].sum())}",
                "ms_per_order": round(ms_per_order, 4)})
            print(name[:16], seed, runs[name][-1], flush=True)

    champ, chall = list(CONFIGS)
    mean = {n: {k: round(float(np.mean([r[k] for r in runs[n]])), 4)
                for k in ("validation_pr_auc", "roc_auc", "pr_auc", "ece", "brier", "precision", "recall",
                          "external_recall", "ms_per_order")} for n in CONFIGS}
    c, f = mean[champ], mean[chall]
    checks = {
        "validation PR-AUC higher": f["validation_pr_auc"] > c["validation_pr_auc"],
        "test ROC-AUC within -0.01": f["roc_auc"] >= c["roc_auc"] - 0.01,
        "test ECE within +0.005": f["ece"] <= c["ece"] + 0.005,
        "latency within +20%": f["ms_per_order"] <= 1.2 * c["ms_per_order"],
    }
    report = {"rule": "all four checks on the mean of three seeds", "mean": mean, "checks": checks,
              "passes": all(checks.values()),
              "pr_auc_change_ci95_per_seed": [delta_ci(y, scores[(champ, s)], scores[(chall, s)],
                                                       average_precision_score) for s in SEEDS],
              "runs": runs}
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    RESULTS.write_text(json.dumps(report, indent=2))
    print(json.dumps({k: report[k] for k in ("mean", "checks", "passes", "pr_auc_change_ci95_per_seed")}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
