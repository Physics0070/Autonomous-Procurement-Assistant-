"""Supplier risk ablation: feature sets x validation scheme, same split, same metric code.

Usage (from ``backend/``)::

    python -m ml.experiments.supplier_ablation

Selection rule (fixed before the run): within a configuration the model with the highest mean
time-ordered validation PR-AUC is chosen. A configuration replaces the shipped model only if it
also passes the acceptance gate in docs/ML_IMPROVEMENT_PLAN.md section 5 on the 2014-15 period.
Test numbers carry 95% bootstrap intervals (1,000 resamples, seed 7).
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
from sklearn.metrics import average_precision_score, roc_auc_score

from ml.features import build_training_frame
from ml.scms import load_scms, scms_orders
from ml.train_reliability import EXTERNAL_FULFILMENT, train_and_evaluate

RESULTS = Path(__file__).resolve().parent / "results"


def bootstrap_ci(y, scores, metric, n=1000, seed=7):
    rng = np.random.default_rng(seed)
    y, scores = np.asarray(y), np.asarray(scores)
    values = []
    for _ in range(n):
        idx = rng.integers(0, len(y), len(y))
        if y[idx].min() == y[idx].max():
            continue
        values.append(metric(y[idx], scores[idx]))
    return [float(np.percentile(values, 2.5)), float(np.percentile(values, 97.5))]


def run(configs) -> list[dict]:
    orders = scms_orders(load_scms())
    frame = build_training_frame(orders)
    test = frame[frame["scheduled_date"].dt.year > 2013]
    y_test = test["late"].to_numpy(int)
    external = (test["fulfil_via"] == EXTERNAL_FULFILMENT).to_numpy()
    rows = []
    for label, kwargs in configs:
        started = time.perf_counter()
        result = train_and_evaluate(orders, **kwargs)
        meta = result.metadata
        x_test = test[meta["feature_columns"]]
        scores = result.pipeline.predict_proba(x_test)[:, 1]
        masked = x_test.copy()
        for column in ("shipment_mode", "fulfil_via"):
            if column in masked:
                masked[column] = "unknown"
        app_scores = result.pipeline.predict_proba(masked)[:, 1]
        row = {
            "config": label, **{k: v for k, v in kwargs.items()},
            "selected": meta["model_name"], "selected_by_cv": meta["selected_by_cv"],
            "cv": {k: {"roc_auc": v["roc_auc"], "pr_auc": v["pr_auc"]} for k, v in meta["cv"].items()},
            "threshold": meta["decision_threshold"],
            "test": {k: meta["test"][k] for k in ("roc_auc", "pr_auc", "precision_late", "recall_late", "brier")},
            "test_roc_ci": bootstrap_ci(y_test, scores, roc_auc_score),
            "test_pr_ci": bootstrap_ci(y_test, scores, average_precision_score),
            "external": {k: meta["test"]["external_vendors"][k] for k in ("roc_auc", "pr_auc", "recall_late")},
            "app_like_roc_auc": float(roc_auc_score(y_test, app_scores)),
            "app_like_external_roc_auc": float(roc_auc_score(y_test[external], app_scores[external])),
            "seconds": round(time.perf_counter() - started, 1),
        }
        rows.append(row)
        print(f"{label:38s} sel={row['selected']:24s} cvPR={meta['cv'][row['selected']]['pr_auc']:.3f} "
              f"testAUC={row['test']['roc_auc']:.4f} {np.round(row['test_roc_ci'], 3)} PR={row['test']['pr_auc']:.4f} "
              f"P={row['test']['precision_late']:.3f} R={row['test']['recall_late']:.3f} "
              f"ext={row['external']['roc_auc']:.3f} appAUC={row['app_like_roc_auc']:.3f}", flush=True)
    return rows


DEFAULT_CONFIGS = [
    ("A champion: v1, shuffled CV, RF", dict(feature_set="v1", cv_scheme="shuffled", model_name="random_forest")),
    ("B v1, temporal CV", dict(feature_set="v1")),
    ("C v2 currency-free, temporal", dict(feature_set="v2")),
    ("D v3 + history features, temporal", dict(feature_set="v3")),
    ("E v3 no categories, temporal", dict(feature_set="v3_nocat")),
    ("F v3, temporal, RF forced", dict(feature_set="v3", model_name="random_forest")),
    ("G v3_nocat, temporal, RF forced", dict(feature_set="v3_nocat", model_name="random_forest")),
]


def main() -> int:
    rows = run(DEFAULT_CONFIGS)
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "supplier_ablation.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print(f"written {RESULTS / 'supplier_ablation.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
