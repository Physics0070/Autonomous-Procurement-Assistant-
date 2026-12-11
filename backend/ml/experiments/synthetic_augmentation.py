"""Does the team's synthetic order data (Autonomous-Procurement-Assistant/backend/ml/data/synthetic) help the
supplier-risk model when it is added to the real SCMS training years?

Re-run with the two flaws the generator's own report admits fixed:
  * the synthetic down-weight is passed straight to the random forest (no wrapper that drops sample_weight), and
  * nothing is chosen on a validation score that saw the validation period: every mixture is scored the same way,
    on the real SCMS 2014-15 test, against the real-only model trained with the same seed.

Synthetic rows only ever enter training. Ranking metrics (ROC-AUC, PR-AUC) are reported because the mixture changes
the base rate, which a calibrator then has to undo; a mixture is worth anything only if it ranks real shipments better.

Usage (from backend/):  python -m ml.experiments.synthetic_augmentation <scms_compatible_orders.csv>
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.base import clone
from sklearn.metrics import average_precision_score, roc_auc_score

from ml.features import ORDER_COLUMNS, build_training_frame
from ml.scms import load_scms, scms_orders
from ml.train_reliability import EXTERNAL_FULFILMENT, FEATURE_SETS, _candidates

RESULTS = Path(__file__).resolve().parent / "results" / "synthetic_augmentation.json"
RATIOS = [0.0, 0.25, 0.5, 1.0, 2.0]       # synthetic rows per real training row
WEIGHTS = [1.0, 0.35]                     # weight of one synthetic row
SEEDS = [42, 117, 2026]
BOOT = 1000


def _boot_delta(y, a, b, ext, seed=7) -> dict:
    rng = np.random.default_rng(seed)
    out = {"roc": [], "pr": []}
    for _ in range(BOOT):
        i = rng.integers(0, len(y), len(y))
        if y[i].min() == y[i].max():
            continue
        out["roc"].append(roc_auc_score(y[i], b[i]) - roc_auc_score(y[i], a[i]))
        out["pr"].append(average_precision_score(y[i], b[i]) - average_precision_score(y[i], a[i]))
    return {k: [round(float(np.percentile(v, 2.5)), 4), round(float(np.percentile(v, 97.5)), 4)] for k, v in out.items()}


def main(argv: list[str] | None = None) -> int:
    path = Path((argv or sys.argv[1:])[0])
    real = build_training_frame(scms_orders(load_scms()))
    train = real[real["scheduled_date"].dt.year <= 2013]
    test = real[real["scheduled_date"].dt.year >= 2014]
    y_train, y_test = train["late"].to_numpy(int), test["late"].to_numpy(int)
    external = (test["fulfil_via"] == EXTERNAL_FULFILMENT).to_numpy()

    synth_orders = pd.read_csv(path)
    synth_orders = synth_orders[synth_orders["split"] == "train"][ORDER_COLUMNS].reset_index(drop=True)
    synth = build_training_frame(synth_orders)
    report = {"synthetic_file": path.name, "synthetic_rows_available": len(synth),
              "synthetic_late_rate": round(float(synth["late"].mean()), 4),
              "real_train_rows": len(train), "real_train_late_rate": round(float(y_train.mean()), 4),
              "test_rows": len(test), "runs": []}

    for feature_set in ["v1", "v2"]:
        numeric, categorical = FEATURE_SETS[feature_set]
        columns = numeric + categorical
        baseline = {}
        for seed in SEEDS:
            model = clone(_candidates(seed, numeric, categorical)["random_forest"])
            baseline[seed] = model.fit(train[columns], y_train).predict_proba(test[columns])[:, 1]
        for ratio in RATIOS:
            for weight in (WEIGHTS if ratio else [1.0]):
                rows = []
                for seed in SEEDS:
                    if ratio:
                        n = min(int(round(ratio * len(train))), len(synth))
                        extra = synth.sample(n=n, random_state=seed)
                        x = pd.concat([train[columns], extra[columns]], ignore_index=True)
                        y = np.concatenate([y_train, extra["late"].to_numpy(int)])
                        w = np.concatenate([np.ones(len(train)), np.full(n, weight)])
                        model = clone(_candidates(seed, numeric, categorical)["random_forest"])
                        scores = model.fit(x, y, classifier__sample_weight=w).predict_proba(test[columns])[:, 1]
                    else:
                        scores = baseline[seed]
                    rows.append({"seed": seed,
                                 "roc_auc": roc_auc_score(y_test, scores),
                                 "pr_auc": average_precision_score(y_test, scores),
                                 "external_roc_auc": roc_auc_score(y_test[external], scores[external]),
                                 "delta_ci95_vs_real_only": _boot_delta(y_test, baseline[seed], scores, external)
                                 if ratio else None})
                report["runs"].append({
                    "features": feature_set, "synthetic_per_real_row": ratio, "synthetic_weight": weight,
                    "roc_auc_mean": round(float(np.mean([r["roc_auc"] for r in rows])), 4),
                    "pr_auc_mean": round(float(np.mean([r["pr_auc"] for r in rows])), 4),
                    "external_roc_auc_mean": round(float(np.mean([r["external_roc_auc"] for r in rows])), 4),
                    "per_seed": [{k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()} for r in rows]})
                last = report["runs"][-1]
                print(f"{feature_set} ratio {ratio:<4} w {weight:<4} ROC {last['roc_auc_mean']:.4f} "
                      f"PR {last['pr_auc_mean']:.4f} ext {last['external_roc_auc_mean']:.4f}", flush=True)
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    RESULTS.write_text(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
