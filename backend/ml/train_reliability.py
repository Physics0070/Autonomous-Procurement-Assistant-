"""Train, evaluate and save the supplier late-delivery risk model.

Usage (from ``backend/``)::

    python -m ml.train_reliability [--output DIR]
"""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.base import clone
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    precision_score,
    recall_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    roc_auc_score,
)
from sklearn.calibration import CalibratedClassifierCV
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from ml.features import (
    CATEGORICAL_FEATURES,
    EXTRA_NUMERIC_FEATURES,
    FEATURE_COLUMNS,
    KNOWLEDGE_GAP_DAYS,
    NUMERIC_FEATURES,
    RECENT_WINDOW,
    build_training_frame,
)
from ml.scms import DATASET_SHA256, load_scms, scms_orders
from ml.temporal import ScoreCalibrator, TimeCalibratedClassifier, expanding_window_folds

DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parent / "artifacts"
MODEL_FILE = "reliability_model.joblib"
METADATA_FILE = "reliability_model.json"
REPORT_FILE = "evaluation_report.md"
EXTERNAL_FULFILMENT = "Direct Drop"


@dataclass
class TrainingResult:
    pipeline: Pipeline
    metadata: dict
    report_markdown: str


FEATURE_SETS = {
    # The Sep 2026 model: absolute order value and quantity (currency-dependent) plus categories.
    "v1": (NUMERIC_FEATURES, CATEGORICAL_FEATURES),
    # Currency-free: the order compared with the supplier's own earlier orders, not its absolute size.
    "v2": ([f for f in NUMERIC_FEATURES if f not in ("log_order_value", "log_quantity")]
           + ["log_value_vs_supplier", "log_quantity_vs_supplier"], CATEGORICAL_FEATURES),
    # v2 plus the extra point-in-time history features.
    "v3": ([f for f in NUMERIC_FEATURES if f not in ("log_order_value", "log_quantity")]
           + EXTRA_NUMERIC_FEATURES, CATEGORICAL_FEATURES),
    # v3 without shipment mode and fulfilment, which the app rarely knows for an Indian PO.
    "v3_nocat": ([f for f in NUMERIC_FEATURES if f not in ("log_order_value", "log_quantity")]
                 + EXTRA_NUMERIC_FEATURES, []),
}


def _candidates(random_state: int, numeric: list[str] = NUMERIC_FEATURES,
                categorical: list[str] = CATEGORICAL_FEATURES) -> dict[str, Pipeline]:
    def pipeline(classifier) -> Pipeline:
        preprocess = ColumnTransformer([
            ("numeric", Pipeline([("impute", SimpleImputer(strategy="median")),
                                  ("scale", StandardScaler())]), numeric),
        ] + ([("categorical", OneHotEncoder(handle_unknown="ignore", sparse_output=False),
               categorical)] if categorical else []))
        return Pipeline([("preprocess", preprocess), ("classifier", classifier)])

    return {
        "logistic_regression": pipeline(LogisticRegression(
            class_weight="balanced", max_iter=2000, random_state=random_state)),
        "random_forest": pipeline(RandomForestClassifier(
            n_estimators=300, max_depth=8, min_samples_leaf=5,
            class_weight="balanced_subsample", n_jobs=-1, random_state=random_state)),
        "hist_gradient_boosting": pipeline(HistGradientBoostingClassifier(
            learning_rate=0.05, max_iter=300, max_depth=4, class_weight="balanced",
            random_state=random_state)),
    }


# Screening beta: for a buyer, missing a late delivery costs more than one needless
# check, so the operating point weights recall above precision.
THRESHOLD_BETA = 2.0


def _best_fbeta_threshold(y_true: np.ndarray, scores: np.ndarray, beta: float = THRESHOLD_BETA) -> float:
    precision, recall, thresholds = precision_recall_curve(y_true, scores)
    b2 = beta * beta
    with np.errstate(divide="ignore", invalid="ignore"):
        fbeta = np.nan_to_num((1 + b2) * precision[:-1] * recall[:-1]
                              / (b2 * precision[:-1] + recall[:-1]))
    return float(thresholds[int(np.argmax(fbeta))])


# Operating point (Dec 2026): the most late orders caught while raising at most this many
# needless warnings per order on the time-ordered validation rows (10 per 100 orders). Chosen
# before looking at the test period; the F1 threshold is still recorded for comparison.
ALERT_BUDGET = 0.10
MIN_SEGMENT_POSITIVES = 20


def _budget_threshold(y_true: np.ndarray, scores: np.ndarray, budget: float = ALERT_BUDGET) -> float:
    """Lowest threshold whose false alerts stay within ``budget`` per row (so recall is highest)."""
    y_true, scores = np.asarray(y_true, dtype=int), np.asarray(scores, dtype=float)
    candidates = np.unique(scores)[::-1]                       # high to low
    negatives = np.sort(scores[y_true == 0])
    false_alerts = len(negatives) - np.searchsorted(negatives, candidates, side="left")
    allowed = candidates[false_alerts / max(len(y_true), 1) <= budget]
    return float(allowed.min()) if len(allowed) else float(candidates[0])


def _row_thresholds(fulfil_via, default: float, by_segment: dict[str, float]) -> np.ndarray:
    return np.array([by_segment.get(str(value), default) for value in fulfil_via], dtype=float)


def _metrics(y_true: np.ndarray, scores: np.ndarray, predicted: np.ndarray) -> dict:
    y_true = np.asarray(y_true, dtype=int)
    both_classes = len(np.unique(y_true)) == 2
    return {
        "rows": int(len(y_true)),
        "late_rate": float(y_true.mean()),
        "roc_auc": float(roc_auc_score(y_true, scores)) if both_classes else None,
        "pr_auc": float(average_precision_score(y_true, scores)) if both_classes else None,
        "macro_f1": float(f1_score(y_true, predicted, average="macro", zero_division=0)),
        # How often a "late" warning is right, and how many late orders are caught.
        "precision_late": float(precision_score(y_true, predicted, zero_division=0)),
        "recall_late": float(recall_score(y_true, predicted, zero_division=0)),
        "brier": float(brier_score_loss(y_true, scores, labels=[0, 1])),
        "mean_score": float(np.mean(scores)),
        "confusion_matrix": confusion_matrix(y_true, predicted, labels=[0, 1]).tolist(),
    }


def _with_external(y_true, scores, predicted, external_mask) -> dict:
    result = _metrics(y_true, scores, predicted)
    result["external_vendors"] = _metrics(
        y_true[external_mask], scores[external_mask], predicted[external_mask])
    return result


def _period(dates: pd.Series) -> dict:
    return {"start": dates.min().date().isoformat(), "end": dates.max().date().isoformat()}


def train_and_evaluate(orders: pd.DataFrame, *, train_end_year: int = 2013,
                       train_end_date: pd.Timestamp | None = None,
                       cv_folds: int = 5, random_state: int = 42,
                       cv_scheme: str = "shuffled", model_name: str | None = None,
                       feature_set: str = "v1", segment_budget: bool = False) -> TrainingResult:
    """Time-ordered training and one honest evaluation on the held-out later period.

    The split is by calendar year, or by `train_end_date` when a caller (an organization
    retraining on its own short history) needs a finer cut.
    """
    frame = build_training_frame(orders)
    is_train = (frame["scheduled_date"] <= pd.Timestamp(train_end_date) if train_end_date is not None
                else frame["scheduled_date"].dt.year <= train_end_year)
    train, test = frame[is_train], frame[~is_train]
    if train.empty or test.empty:
        raise ValueError("time split left the training or test period empty")
    numeric, categorical = FEATURE_SETS[feature_set]
    feature_columns = list(numeric) + list(categorical)
    x_train, y_train = train[feature_columns], train["late"].to_numpy(dtype=int)
    x_test, y_test = test[feature_columns], test["late"].to_numpy(dtype=int)

    # Model selection, calibration and thresholds use the training period only.
    # cv_scheme="shuffled" is the Sep 2026 recipe of the shipped champion (shuffled stratified
    # k-fold; it mixes years and over-reports CV accuracy). cv_scheme="temporal" uses
    # expanding-window folds: each validation block comes after its training rows, and training
    # rows not yet delivered at the block's first decision are dropped. In Dec 2026 the temporal
    # recipe's choices failed the acceptance gate, so the champion recipe stays the default and
    # the time-ordered check below is reported for every model (docs/ML_ADDENDUM_2026-12.md).
    candidates = _candidates(random_state, list(numeric), list(categorical))
    if cv_scheme == "temporal":
        folds = expanding_window_folds(train["scheduled_date"].to_numpy(), train["delivered_date"].to_numpy(),
                                       y_train, cv_folds, knowledge_gap_days=KNOWLEDGE_GAP_DAYS)
        if not folds:
            raise ValueError("too little history for time-ordered validation folds")
    elif cv_scheme == "shuffled":
        folds = list(StratifiedKFold(n_splits=cv_folds, shuffle=True,
                                     random_state=random_state).split(x_train, y_train))
    else:
        raise ValueError(f"unknown cv_scheme {cv_scheme!r}")
    validated = np.unique(np.concatenate([val for _, val in folds]))
    cv_scores: dict[str, dict] = {}
    out_of_fold: dict[str, np.ndarray] = {}
    for name, candidate in candidates.items():
        oof = np.full(len(train), np.nan)
        roc, pr = [], []
        for fit_index, val_index in folds:
            model = clone(candidate).fit(x_train.iloc[fit_index], y_train[fit_index])
            scores = model.predict_proba(x_train.iloc[val_index])[:, 1]
            oof[val_index] = scores
            roc.append(roc_auc_score(y_train[val_index], scores))
            pr.append(average_precision_score(y_train[val_index], scores))
        cv_scores[name] = {"roc_auc": float(np.mean(roc)), "pr_auc": float(np.mean(pr)),
                           "folds": [{"rows": int(len(v)), "roc_auc": float(r), "pr_auc": float(a)}
                                     for (_, v), r, a in zip(folds, roc, pr)]}
        out_of_fold[name] = oof
    selected_by_cv = max(cv_scores, key=lambda name: cv_scores[name]["pr_auc"])
    # A caller may keep the current champion when the CV winner failed the acceptance gate
    # (see docs/ML_IMPROVEMENT_PLAN.md, section 5); the CV winner is still recorded.
    model_name = model_name or selected_by_cv

    # Time-ordered check of the selected model, reported whatever scheme chose it: how well it
    # ranks later shipments when trained only on earlier ones (Phase 1, Dec 2026).
    temporal_folds = (folds if cv_scheme == "temporal" else expanding_window_folds(
        train["scheduled_date"].to_numpy(), train["delivered_date"].to_numpy(), y_train, cv_folds,
        knowledge_gap_days=KNOWLEDGE_GAP_DAYS))
    temporal_check = []
    for fit_index, val_index in temporal_folds:
        scores = clone(candidates[model_name]).fit(x_train.iloc[fit_index], y_train[fit_index]).predict_proba(
            x_train.iloc[val_index])[:, 1]
        dates = train["scheduled_date"].iloc[val_index]
        temporal_check.append({"from": dates.min().date().isoformat(), "to": dates.max().date().isoformat(),
                               "rows": int(len(val_index)), "late": int(y_train[val_index].sum()),
                               "roc_auc": float(roc_auc_score(y_train[val_index], scores)),
                               "pr_auc": float(average_precision_score(y_train[val_index], scores))})

    # Calibration. The candidates are class-weighted, which makes their scores good for
    # ranking but far too high to read as probabilities, so the selected model is calibrated
    # and a displayed percentage means what it says. Isotonic needs plenty of positives;
    # below that sigmoid is the safer fit.
    # Two operating points. The app ships the decision one (risk bands derive from it); the
    # screening point is reported so the trade-off is visible.
    segment_thresholds: dict[str, float] = {}
    if cv_scheme == "shuffled":
        # The Sep 2026 recipe, unchanged so the shipped champion can be reproduced exactly:
        # CalibratedClassifierCV over the shuffled folds, F1 threshold on its out-of-fold output.
        shuffled = StratifiedKFold(n_splits=cv_folds, shuffle=True, random_state=random_state)
        y_validated = y_train
        raw_oof = out_of_fold[model_name]
        positives = int(y_train.sum())
        calibration_method = "isotonic" if positives >= 1000 else "sigmoid"
        calibrated = CalibratedClassifierCV(clone(candidates[model_name]), method=calibration_method, cv=shuffled)
        calibrated_oof = cross_val_predict(calibrated, x_train, y_train, cv=shuffled,
                                           method="predict_proba", n_jobs=None)[:, 1]
        f1_threshold = _best_fbeta_threshold(y_train, calibrated_oof, beta=1.0)
        threshold = f1_threshold
        # Phase 3 (Dec 2026), rule fixed in docs/ML_IMPROVEMENT_PLAN.md before the test period was
        # examined: each fulfilment segment with enough late rows gets the alert-budget threshold
        # (most late rows caught with at most ALERT_BUDGET needless warnings per order) from the
        # same out-of-fold predictions. Ranking and probabilities are unchanged; only the cut moves.
        if segment_budget:
            segments = train["fulfil_via"].to_numpy()
            for segment in pd.unique(segments):
                mask = segments == segment
                if str(segment) != "unknown" and y_train[mask].sum() >= MIN_SEGMENT_POSITIVES:
                    segment_thresholds[str(segment)] = _budget_threshold(y_train[mask], calibrated_oof[mask])
        pipeline = clone(calibrated).fit(x_train, y_train)
    else:
        # Calibrator fitted on the selected model's time-ordered out-of-fold scores; threshold
        # from the alert budget, overall and per fulfilment segment with enough late rows.
        y_validated = y_train[validated]
        raw_oof = out_of_fold[model_name][validated]
        positives = int(y_validated.sum())
        calibration_method = "isotonic" if positives >= 1000 else "sigmoid"
        calibrator = ScoreCalibrator(calibration_method).fit(raw_oof, y_validated)
        calibrated_oof = calibrator.transform(raw_oof)
        f1_threshold = _best_fbeta_threshold(y_validated, calibrated_oof, beta=1.0)
        threshold = _budget_threshold(y_validated, calibrated_oof)
        validated_segments = train["fulfil_via"].to_numpy()[validated]
        for segment in pd.unique(validated_segments):
            in_segment = validated_segments == segment
            if y_validated[in_segment].sum() >= MIN_SEGMENT_POSITIVES and str(segment) != "unknown":
                segment_thresholds[str(segment)] = _budget_threshold(
                    y_validated[in_segment], calibrated_oof[in_segment])
        pipeline = TimeCalibratedClassifier(clone(candidates[model_name]).fit(x_train, y_train), calibrator)
        pipeline.classes_ = np.array([0, 1])
    screening_threshold = _best_fbeta_threshold(y_validated, calibrated_oof, beta=THRESHOLD_BETA)
    uncalibrated = clone(candidates[model_name]).fit(x_train, y_train)

    # Test period.
    external = (test["fulfil_via"] == EXTERNAL_FULFILMENT).to_numpy()
    test_scores = pipeline.predict_proba(x_test)[:, 1]
    test_cut = _row_thresholds(test["fulfil_via"].to_numpy(), threshold, segment_thresholds)
    test_metrics = _with_external(y_test, test_scores, (test_scores >= test_cut).astype(int),
                                  external)
    screening_metrics = _metrics(y_test, test_scores, (test_scores >= screening_threshold).astype(int))
    raw_scores = uncalibrated.predict_proba(x_test)[:, 1]
    raw_threshold = _best_fbeta_threshold(y_validated, raw_oof)
    calibration = {
        "method": calibration_method,
        "brier_before": float(brier_score_loss(y_test, raw_scores, labels=[0, 1])),
        "brier_after": test_metrics["brier"],
        "mean_score_before": float(np.mean(raw_scores)),
        "mean_score_after": test_metrics["mean_score"],
        "observed_late_rate": test_metrics["late_rate"],
        "decision_threshold_before": raw_threshold,
    }

    base_late_rate = float(y_train.mean())
    zeros = np.zeros(len(test))
    prior_train = 1.0 - train["prior_on_time_rate"].fillna(1.0 - base_late_rate).to_numpy()
    prior_test = 1.0 - test["prior_on_time_rate"].fillna(1.0 - base_late_rate).to_numpy()
    prior_threshold = _best_fbeta_threshold(y_train, prior_train)
    baselines = {
        "always_on_time": _with_external(y_test, zeros, zeros.astype(int), external),
        "prior_on_time_rate": {
            **_with_external(y_test, prior_test, (prior_test >= prior_threshold).astype(int),
                             external),
            "decision_threshold": prior_threshold,
        },
    }

    importance = permutation_importance(pipeline, x_test, y_test, scoring="average_precision",
                                        n_repeats=10, random_state=random_state)
    importances = {feature: float(value)
                   for feature, value in zip(feature_columns, importance.importances_mean)}

    trained_at = datetime.now(timezone.utc)
    train_period, test_period = _period(train["scheduled_date"]), _period(test["scheduled_date"])
    metadata = {
        "model_version": f"reliability-scms-{trained_at:%Y%m%d}",
        "model_name": model_name,
        "selected_by_cv": selected_by_cv,
        "trained_at": trained_at.isoformat(timespec="seconds"),
        "trained_on": (f"USAID SCMS delivery history {train_period['start'][:4]}-"
                       f"{train_period['end'][:4]} ({len(train):,} shipments)"),
        "dataset_sha256": DATASET_SHA256,
        "label": "late = delivered_date > scheduled_date",
        "feature_columns": feature_columns,
        "feature_set": feature_set,
        "knowledge_gap_days": KNOWLEDGE_GAP_DAYS,
        "recent_window": RECENT_WINDOW,
        "decision_threshold": threshold,
        "f1_threshold": f1_threshold,
        "alert_budget": ALERT_BUDGET if cv_scheme == "temporal" else None,
        "segment_thresholds": segment_thresholds,
        "threshold_objective": (f"most late orders caught with at most {ALERT_BUDGET:.0%} needless warnings per order "
                               "on time-ordered validation predictions" if cv_scheme == "temporal"
                               else "F1 on out-of-fold (shuffled) training-period predictions"),
        "screening_threshold": screening_threshold,
        "screening_beta": THRESHOLD_BETA,
        "screening_test": screening_metrics,
        "calibration": calibration,
        "base_late_rate": base_late_rate,
        "sklearn_version": sklearn.__version__,
        "random_state": random_state,
        "cv_folds": cv_folds,
        "cv_scheme": cv_scheme,
        "cv_folds_used": len(folds),
        "cv_validated_rows": int(len(validated)),
        "temporal_check": temporal_check,
        "train_rows": int(len(train)),
        "test_rows": int(len(test)),
        "train_period": train_period,
        "test_period": test_period,
        "cv": cv_scores,
        "cv_calibrated_pr_auc": float(average_precision_score(y_validated, calibrated_oof)),
        "test": test_metrics,
        "baselines": baselines,
        "risk_bands": {"medium": threshold / 2, "high": threshold},
        "permutation_importance": importances,
    }
    return TrainingResult(pipeline, metadata, _report(metadata, train, test))


def _number(value, digits: int = 4) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def _metric_row(label: str, metrics: dict) -> str:
    return (f"| {label} | {metrics['rows']:,} | {metrics['late_rate']:.1%} | "
            f"{_number(metrics['roc_auc'])} | {_number(metrics['pr_auc'])} | "
            f"{_number(metrics['macro_f1'])} | {_number(metrics.get('precision_late'), 3)} | "
            f"{_number(metrics.get('recall_late'), 3)} | {_number(metrics['brier'])} |")


_METRIC_HEADER = ("| Scorer | Rows | Late rate | ROC-AUC | PR-AUC | Macro-F1 | Precision | Recall | Brier |\n"
                  "|---|---:|---:|---:|---:|---:|---:|---:|---:|")


def results_table(metadata: dict) -> str:
    """Markdown table: model and baselines, all test-period rows and external vendors only."""
    test, baselines = metadata["test"], metadata["baselines"]
    rows = [_METRIC_HEADER]
    for subset, pick in [("all shipments", lambda m: m),
                         ("external vendors", lambda m: m["external_vendors"])]:
        rows.append(_metric_row(f"{metadata['model_name']} ({subset})", pick(test)))
        rows.append(_metric_row(f"baseline: always on time ({subset})",
                                pick(baselines["always_on_time"])))
        rows.append(_metric_row(f"baseline: prior on-time rate ({subset})",
                                pick(baselines["prior_on_time_rate"])))
    return "\n".join(rows)


def _temporal_rows(meta: dict) -> str:
    return "\n".join(f"| {f['from']} to {f['to']} | {f['rows']:,} | {f['late']:,} | {f['roc_auc']:.4f} | "
                     f"{f['pr_auc']:.4f} |" for f in meta.get("temporal_check", [])) or "| (no fold) | | | | |"


def _segment_text(meta: dict) -> str:
    segments = meta.get("segment_thresholds") or {}
    if not segments:
        return ""
    return "; per fulfilment segment: " + ", ".join(f"{k} {v:.4f}" for k, v in segments.items())


def _scheme_text(meta: dict) -> str:
    if meta.get("cv_scheme", "shuffled") == "temporal":
        return (f"{meta['cv_folds_used']} expanding-window folds in date order; each validation block comes "
                f"after its training rows, and training rows not yet delivered {meta['knowledge_gap_days']} days "
                f"before the block starts are left out ({meta['cv_validated_rows']:,} training rows validated).")
    return f"{meta['cv_folds']}-fold shuffled stratified cross-validation, `random_state={meta['random_state']}`."


def _report(meta: dict, train: pd.DataFrame, test: pd.DataFrame) -> str:
    test_metrics = meta["test"]
    external = test_metrics["external_vendors"]
    screening = meta["screening_test"]
    (tn, fp), (fn, tp) = test_metrics["confusion_matrix"]
    cv_rows = "\n".join(
        f"| {name}{' (selected)' if name == meta['model_name'] else ''} | "
        f"{_number(scores['roc_auc'])} | {_number(scores['pr_auc'])} |"
        for name, scores in meta["cv"].items()
    )
    importance_rows = "\n".join(
        f"| {feature} | {value:.4f} |"
        for feature, value in sorted(meta["permutation_importance"].items(),
                                     key=lambda item: item[1], reverse=True)
    )
    train_external = (train["fulfil_via"] == EXTERNAL_FULFILMENT)
    yearly = test.groupby(test["scheduled_date"].dt.year)["late"].agg(["size", "mean"])
    yearly_train = train.groupby(train["scheduled_date"].dt.year)["late"].mean()
    tree_note = (
        "Tree models give flat scores outside the range they were trained on, so a supplier "
        "that is late far more often than any SCMS supplier is not scored as riskier than a "
        "moderately unreliable one, and may not reach the high band."
        if meta["model_name"] != "logistic_regression"
        else "Scores for suppliers far outside that range are extrapolations."
    )
    return f"""# Supplier late-delivery risk model

Model version `{meta['model_version']}`, trained {meta['trained_at']} with scikit-learn
{meta['sklearn_version']}. Selected model: **{meta['model_name']}**.

## Dataset

- Source: USAID Supply Chain Management System (SCMS) Delivery History, 10,324 shipments
  (SHA-256 `{meta['dataset_sha256']}`); see `ml/data/README.md`.
- Label: {meta['label']}.
- Training period (scheduled delivery date): {meta['train_period']['start']} to
  {meta['train_period']['end']}, {meta['train_rows']:,} shipments, late rate
  {meta['base_late_rate']:.2%} ({int(train_external.sum()):,} external-vendor shipments, late rate
  {train.loc[train_external, 'late'].mean():.2%}).
- Test period: {meta['test_period']['start']} to {meta['test_period']['end']},
  {meta['test_rows']:,} shipments, late rate {test_metrics['late_rate']:.2%}
  ({external['rows']:,} external-vendor shipments, late rate {external['late_rate']:.2%}).
- Late rate by training year: {', '.join(f'{year}: {rate:.1%}' for year, rate in yearly_train.items())}.
  By test year: {', '.join(f'{year}: {row["mean"]:.1%} of {int(row["size"]):,}' for year, row in yearly.iterrows())}.
- "External vendors" means `Fulfill Via = Direct Drop`; the other shipments come from
  SCMS's own regional distribution centres (one supplier key, "SCMS from RDC").

## Leakage controls

- Time-ordered split: the model is fitted only on shipments scheduled up to
  {meta['train_period']['end'][:4]} and evaluated on later ones.
- Each shipment's features use only the same supplier's shipments **delivered** before a
  knowledge cutoff of scheduled date minus {meta['knowledge_gap_days']} days, so outcomes that
  were not yet known are never used, and the shipment's own outcome never is.
- Features: {', '.join(f'`{name}`' for name in meta['feature_columns'])}.
  Excluded: actual and recorded delivery dates, freight and insurance (known only
  afterwards), country and product (domain-specific).
- Model selection, calibration and the decision threshold use the training period only:
  {_scheme_text(meta)}
  The test period was used once, for the numbers below.

## Model selection (cross-validation)

Mean over {meta['cv_folds_used']} validation folds of the training period ({meta['cv_scheme']}); the model
with the highest PR-AUC is selected and refitted on the whole training period.

| Model | ROC-AUC | PR-AUC |
|---|---:|---:|
{cv_rows}

Decision threshold ({meta['threshold_objective']}):
{meta['decision_threshold']:.4f}{_segment_text(meta)}. Risk bands: medium from {meta['risk_bands']['medium']:.4f},
high from {meta['risk_bands']['high']:.4f}.

## Time-ordered check of the selected model

Expanding-window folds inside the training period: the model is fitted on earlier shipments
only (those delivered {meta['knowledge_gap_days']} days before the block starts) and scored on the
next block. This is the honest estimate of how it ranks *future* shipments; shuffled folds mix
years and read higher.

| Validation block | Rows | Late | ROC-AUC | PR-AUC |
|---|---:|---:|---:|---:|
{_temporal_rows(meta)}

## Test period results

| Subset | Rows | Late rate | ROC-AUC | PR-AUC | Macro-F1 | Precision | Recall | Brier | Mean score |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| All shipments | {test_metrics['rows']:,} | {test_metrics['late_rate']:.2%} | {_number(test_metrics['roc_auc'])} | {_number(test_metrics['pr_auc'])} | {_number(test_metrics['macro_f1'])} | {_number(test_metrics['precision_late'], 3)} | {_number(test_metrics['recall_late'], 3)} | {_number(test_metrics['brier'])} | {_number(test_metrics['mean_score'])} |
| External vendors | {external['rows']:,} | {external['late_rate']:.2%} | {_number(external['roc_auc'])} | {_number(external['pr_auc'])} | {_number(external['macro_f1'])} | {_number(external['precision_late'], 3)} | {_number(external['recall_late'], 3)} | {_number(external['brier'])} | {_number(external['mean_score'])} |

Confusion matrix, all test shipments, at threshold {meta['decision_threshold']:.4f}:

| | Predicted on time | Predicted late |
|---|---:|---:|
| Actually on time | {tn:,} | {fp:,} |
| Actually late | {fn:,} | {tp:,} |

"Precision" is how often a "late" warning is right; "recall" is the share of late shipments
caught. At this threshold the model catches {test_metrics['recall_late']:.0%} of late shipments,
and {test_metrics['precision_late']:.0%} of its warnings are correct.

## Operating points

The shipped threshold balances the two errors. A deployment that would rather catch almost
every late delivery, and accept more needless checks, can use the screening threshold instead
(F{meta['screening_beta']:g}, recall weighted above precision). Both are measured on the same
calibrated model and the same test period.

| Operating point | Threshold | Precision | Recall | Orders flagged |
|---|---:|---:|---:|---:|
| Shipped (balanced F1) | {meta['decision_threshold']:.4f} | {test_metrics['precision_late']:.3f} | {test_metrics['recall_late']:.3f} | {(test_metrics['confusion_matrix'][0][1] + test_metrics['confusion_matrix'][1][1]) / test_metrics['rows']:.1%} |
| Screening (F{meta['screening_beta']:g}) | {meta['screening_threshold']:.4f} | {screening['precision_late']:.3f} | {screening['recall_late']:.3f} | {(screening['confusion_matrix'][0][1] + screening['confusion_matrix'][1][1]) / screening['rows']:.1%} |

## Calibration

The selected model is class-weighted, which makes its raw scores good for ranking but far too
high to read as probabilities. Its scores pass through a {meta['calibration']['method']} calibrator
fitted on its out-of-fold validation scores from the training period, so a displayed
percentage can be read literally.

| | Mean predicted | Brier (lower is better) |
|---|---:|---:|
| Before calibration | {_number(meta['calibration']['mean_score_before'])} | {_number(meta['calibration']['brier_before'])} |
| After calibration | {_number(meta['calibration']['mean_score_after'])} | {_number(meta['calibration']['brier_after'])} |
| Observed late rate | {meta['calibration']['observed_late_rate']:.4f} | - |

## Baselines

Same test period. "Always on time" scores every shipment 0. "Prior on-time rate" scores a
shipment as 1 - the supplier's prior on-time rate (training late rate when the supplier has
no history), with its own F1-maximising threshold from the training period
({meta['baselines']['prior_on_time_rate']['decision_threshold']:.4f}).

{results_table(meta)}

## Feature importance

Permutation importance of the selected model on the test period (mean drop in PR-AUC over
10 shuffles; values near zero or negative mean the model does not rely on the feature).

| Feature | Importance |
|---|---:|
{importance_rows}

## Limitations

- Health-commodity domain: SCMS shipped HIV/AIDS and malaria medicines and test kits to
  public health programmes. Delivery behaviour of other suppliers and industries may differ,
  so scores for an organisation's own suppliers are indicative only.
- Year-to-year drift: the late rate moves a lot between years (see Dataset), so a model
  fitted on 2006-{meta['train_period']['end'][:4]} is tested on a period with a different base rate.
- Low positive rate: about {meta['base_late_rate']:.0%} of training shipments are late, and
  {external['late_rate']:.1%} of external-vendor test shipments, so PR-AUC and F1 are more
  informative than accuracy, and small subsets give noisy estimates.
- Features intentionally exclude country and product so the model transfers to any
  organisation's purchase-order history; this costs accuracy that SCMS-specific features
  might add.
- Cross-validated scores ({meta['cv_scheme']} folds) and the test period need not agree
  ({meta['model_name']}: CV PR-AUC {_number(meta['cv'][meta['model_name']]['pr_auc'])}, test PR-AUC
  {_number(test_metrics['pr_auc'])}). Shuffled folds mix years and read high; the time-ordered check
  above is the honest estimate of ranking *future* shipments, and it is much weaker in 2010-2013.
- Calibration is fitted on the training period and applied to a later one with a different base
  rate ({meta['base_late_rate']:.2%} then, {test_metrics['late_rate']:.2%} in the test period), so
  the probabilities are close but not exact: mean predicted {_number(test_metrics['mean_score'])}
  against {test_metrics['late_rate']:.2%} observed.
- Narrow training range: the lowest prior on-time rate of any training shipment's supplier is
  {train['prior_on_time_rate'].min():.0%}. {tree_note}
- More than half of all shipments share one supplier key ("SCMS from RDC"). For those rows
  the history features describe SCMS's whole warehouse network, and `prior_count` grows
  steadily with calendar time, so the model can partly use it as a proxy for the period.
"""


def save_artifacts(result: TrainingResult, output_dir: Path) -> None:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    joblib.dump(result.pipeline, output_dir / MODEL_FILE, compress=3)
    (output_dir / METADATA_FILE).write_text(json.dumps(result.metadata, indent=2),
                                            encoding="utf-8")
    (output_dir / REPORT_FILE).write_text(result.report_markdown, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Train the supplier late-delivery risk model.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_DIR,
                        help="directory for the model, metadata and report")
    parser.add_argument("--cv", choices=["shuffled", "temporal"], default="shuffled",
                        help="validation scheme (shuffled = shipped champion recipe)")
    parser.add_argument("--features", choices=sorted(FEATURE_SETS), default="v1")
    parser.add_argument("--model", choices=["logistic_regression", "random_forest", "hist_gradient_boosting"],
                        default=None, help="keep this model instead of the CV winner")
    parser.add_argument("--no-segment-budget", action="store_true",
                        help="one overall threshold (the Sep 2026 behaviour) instead of per-segment ones")
    args = parser.parse_args(argv)
    result = train_and_evaluate(scms_orders(load_scms()), cv_scheme=args.cv, feature_set=args.features,
                                model_name=args.model, segment_budget=not args.no_segment_budget)
    save_artifacts(result, args.output)
    print(f"Selected model: {result.metadata['model_name']} "
          f"(threshold {result.metadata['decision_threshold']:.4f})")
    print(results_table(result.metadata))
    print(f"Artifacts written to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
