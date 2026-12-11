"""Can a supplier-risk model trained from scratch on synthetic orders only work on real shipments?

The team's synthetic SCMS-style orders are the whole training set here: no real row is used for training. Every model
is scored on the real SCMS 2014-15 test, against the real-only model (trained on real 2006-13) with the same seed.
The synthetic test split is scored too, to show how a synthetic score compares with the real one.

Usage (from backend/):  python -m ml.experiments.synthetic_only <scms_compatible_orders.csv>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.metrics import average_precision_score, roc_auc_score

from ml.experiments.synthetic_augmentation import _boot_delta
from ml.features import ORDER_COLUMNS, build_training_frame
from ml.scms import load_scms, scms_orders
from ml.train_reliability import EXTERNAL_FULFILMENT, FEATURE_SETS, _candidates

RESULTS = Path(__file__).resolve().parent / "results" / "synthetic_only.json"
SEEDS = [42, 117, 2026]


def _scores(y, p, external) -> dict:
    return {"roc_auc": round(float(roc_auc_score(y, p)), 4), "pr_auc": round(float(average_precision_score(y, p)), 4),
            "external_roc_auc": round(float(roc_auc_score(y[external], p[external])), 4)}


def main(argv: list[str] | None = None) -> int:
    path = Path((argv or sys.argv[1:])[0])
    real = build_training_frame(scms_orders(load_scms()))
    train = real[real["scheduled_date"].dt.year <= 2013]
    test = real[real["scheduled_date"].dt.year >= 2014]
    y_train, y_test = train["late"].to_numpy(int), test["late"].to_numpy(int)
    external = (test["fulfil_via"] == EXTERNAL_FULFILMENT).to_numpy()

    orders = pd.read_csv(path)
    synth = {s: build_training_frame(orders[orders["split"] == s][ORDER_COLUMNS].reset_index(drop=True))
             for s in ["train", "test"]}
    numeric, categorical = FEATURE_SETS["v1"]
    columns = numeric + categorical
    report = {"synthetic_file": path.name, "synthetic_train_rows": len(synth["train"]),
              "synthetic_late_rate": round(float(synth["train"]["late"].mean()), 4),
              "real_train_rows": len(train), "real_test_rows": len(test), "models": {}}

    for name in ["random_forest", "logistic_regression"]:
        rows = []
        for seed in SEEDS:
            base = clone(_candidates(seed, numeric, categorical)[name]).fit(train[columns], y_train)
            p_real_model = base.predict_proba(test[columns])[:, 1]
            runs = {"real_only (7,779 real rows)": (train, p_real_model)}
            same_size = synth["train"].sample(n=len(train), random_state=seed)
            for label, frame in [("synthetic_only, same size (7,779 rows)", same_size),
                                 (f"synthetic_only, all ({len(synth['train']):,} rows)", synth["train"])]:
                model = clone(_candidates(seed, numeric, categorical)[name]).fit(frame[columns], frame["late"].to_numpy(int))
                runs[label] = (frame, model.predict_proba(test[columns])[:, 1], model)
            for label, run in runs.items():
                entry = {"seed": seed, "label": label, **_scores(y_test, run[1], external)}
                if label.startswith("synthetic"):
                    entry["change_ci95_vs_real_only"] = _boot_delta(y_test, p_real_model, run[1], external)
                    y_s = synth["test"]["late"].to_numpy(int)
                    entry["synthetic_test_roc_auc"] = round(float(roc_auc_score(
                        y_s, run[2].predict_proba(synth["test"][columns])[:, 1])), 4)
                rows.append(entry)
        summary = {}
        for label in dict.fromkeys(r["label"] for r in rows):
            group = [r for r in rows if r["label"] == label]
            summary[label] = {k: round(float(np.mean([r[k] for r in group])), 4)
                              for k in ["roc_auc", "pr_auc", "external_roc_auc", "synthetic_test_roc_auc"] if k in group[0]}
            print(name, label, summary[label], flush=True)
        report["models"][name] = {"mean_over_seeds": summary, "per_seed": rows}
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    RESULTS.write_text(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
