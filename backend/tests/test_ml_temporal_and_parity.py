"""Phase 1-3 regressions (Dec 2026): time-ordered folds, point-in-time features,
currency parity between training and the app, and segment-aware risk bands."""
import numpy as np
import pandas as pd
import pytest

from app.services.analytics.reliability_ml import UNITS_PER_USD, in_currency, model_currency, orders_frame
from ml.features import EXTRA_NUMERIC_FEATURES, ORDER_COLUMNS, build_training_frame, features_for_order
from ml.reliability_model import ReliabilityModel
from ml.temporal import ScoreCalibrator, TimeCalibratedClassifier, expanding_window_folds
from ml.train_reliability import _budget_threshold


def _dates(days):
    return np.array([np.datetime64("2020-01-01") + np.timedelta64(int(d), "D") for d in days], dtype="datetime64[ns]")


# ---- time-ordered folds -------------------------------------------------------------------

def test_every_validation_block_comes_after_its_training_rows_and_their_outcomes():
    rng = np.random.default_rng(0)
    scheduled = _dates(np.sort(rng.integers(0, 2000, 600)))
    delivered = scheduled + np.timedelta64(20, "D")
    y = rng.integers(0, 2, 600)
    folds = expanding_window_folds(scheduled, delivered, y, 5, knowledge_gap_days=30, min_train_positives=1)
    assert len(folds) >= 3
    for train, val in folds:
        first_decision = scheduled[val].min() - np.timedelta64(30, "D")
        assert scheduled[train].max() < scheduled[val].min()
        assert delivered[train].max() < first_decision          # labels known before validation starts
        assert not set(train) & set(val)


def test_no_date_is_split_across_a_fold_boundary():
    scheduled = _dates([0] * 50 + [10] * 50 + [20] * 50 + [30] * 50)
    y = np.tile([0, 1], 100)
    for train, val in expanding_window_folds(scheduled, scheduled, y, 3, min_train_positives=1):
        assert not set(scheduled[train]) & set(scheduled[val])


def test_folds_with_too_few_late_rows_to_learn_from_are_dropped():
    scheduled = _dates(range(400))
    y = np.zeros(400, dtype=int)
    y[::10] = 1                                    # 10 late rows per block of 100
    folds = expanding_window_folds(scheduled, scheduled, y, 3, min_train_positives=15)
    assert [int(y[train].sum()) for train, _ in folds] == [20, 30]
    # Nothing qualifies: the fold with the most history is kept rather than none.
    fallback = expanding_window_folds(scheduled, scheduled, y, 3, min_train_positives=1000)
    assert len(fallback) == 1 and y[fallback[0][0]].sum() == 30


def test_calibrated_wrapper_keeps_the_calibrator_when_refitted():
    from sklearn.linear_model import LogisticRegression
    x = np.linspace(-3, 3, 200).reshape(-1, 1)
    y = (x[:, 0] + np.random.default_rng(1).normal(0, 1, 200) > 0).astype(int)
    base = LogisticRegression().fit(x, y)
    calibrator = ScoreCalibrator("sigmoid").fit(base.predict_proba(x)[:, 1], y)
    model = TimeCalibratedClassifier(base, calibrator).fit(x, y)
    p = model.predict_proba(x)
    assert p.shape == (200, 2) and np.allclose(p.sum(axis=1), 1.0)
    assert model.calibrator is calibrator


def test_alert_budget_threshold_respects_the_budget():
    rng = np.random.default_rng(3)
    y = rng.integers(0, 2, 1000)
    scores = np.clip(y * 0.3 + rng.normal(0.3, 0.2, 1000), 0, 1)
    cut = _budget_threshold(y, scores, budget=0.10)
    assert ((scores >= cut) & (y == 0)).sum() / len(y) <= 0.10
    lower = scores[scores < cut]
    if len(lower):   # one step lower would break the budget
        assert ((scores >= lower.max()) & (y == 0)).sum() / len(y) > 0.10


# ---- point-in-time features -----------------------------------------------------------------

def _orders(rows):
    return pd.DataFrame(rows, columns=ORDER_COLUMNS)


ROWS = [
    ("S", "2020-01-01", "2020-01-05", 100.0, 10, "Air", "Direct Drop"),   # 4 days late
    ("S", "2020-02-01", "2020-02-01", 200.0, 20, "Air", "Direct Drop"),   # on time
    ("S", "2020-03-01", "2020-03-09", 400.0, 40, "Air", "Direct Drop"),   # 8 days late
    ("S", "2020-06-01", "2020-06-01", 800.0, 80, "Air", "Direct Drop"),
]


def test_extra_features_use_only_earlier_deliveries():
    frame = build_training_frame(_orders(ROWS))
    last = frame.iloc[3]          # cutoff 2020-05-02: the first three are known
    assert last["consecutive_late"] == 1
    assert last["smoothed_late_rate"] == pytest.approx((2 + 5 * 0.10) / (3 + 5))
    assert last["late_rate_90d"] == pytest.approx(1.0)       # window from 2 Feb: only the late March delivery
    assert last["log_value_vs_supplier"] == pytest.approx(np.log(800) - np.mean(np.log([100, 200, 400])))
    first = frame.iloc[0]
    assert first["smoothed_late_rate"] == pytest.approx(0.10)   # explicit cold start, not invented history
    assert np.isnan(first["log_value_vs_supplier"])


def test_changing_a_later_outcome_never_changes_an_earlier_rows_features():
    base = build_training_frame(_orders(ROWS))
    changed = list(ROWS)
    changed[3] = ("S", "2020-06-01", "2020-09-30", 800.0, 80, "Air", "Direct Drop")
    after = build_training_frame(_orders(changed))
    columns = EXTRA_NUMERIC_FEATURES + ["prior_on_time_rate", "recent_late_rate"]
    pd.testing.assert_frame_equal(base.loc[:2, columns], after.loc[:2, columns])


def test_training_and_serving_compute_the_same_features():
    history = _orders(ROWS[:3])
    order = dict(zip(ORDER_COLUMNS, ROWS[3]))
    order["scheduled_date"] = pd.Timestamp(order["scheduled_date"])
    served = features_for_order(history, order).iloc[0]
    trained = build_training_frame(_orders(ROWS)).iloc[3]
    for column in served.index:
        a, b = served[column], trained[column]
        assert (pd.isna(a) and pd.isna(b)) or a == pytest.approx(b) or a == b, column


def test_relative_value_features_do_not_depend_on_currency():
    rupees = [(s, a, b, v * 83.0, q, m, f) for s, a, b, v, q, m, f in ROWS]
    usd = build_training_frame(_orders(ROWS))
    inr = build_training_frame(_orders(rupees))
    for column in ["log_value_vs_supplier", "log_quantity_vs_supplier"]:
        pd.testing.assert_series_equal(usd[column], inr[column])


# ---- the app's currency conversion (phase 2) -------------------------------------------------

def _po(total, currency="INR", day=1):
    return {"supplier_id": "S1", "expected_delivery_date": f"2025-0{day}-10", "delivered_at": f"2025-0{day}-12",
            "pricing": {"total": total, "currency": currency}, "lines": [{"quantity": 5}], "terms": {}}


def test_rupee_orders_reach_the_scms_model_in_dollars():
    orders = orders_frame([_po(83_000.0)])
    assert orders.loc[0, "currency"] == "INR"
    converted = in_currency(orders, "USD")
    assert converted.loc[0, "order_value"] == pytest.approx(83_000.0 / UNITS_PER_USD["INR"])


def test_unknown_currency_becomes_missing_not_misscaled():
    converted = in_currency(orders_frame([_po(1000.0, "XYZ")]), "USD")
    assert np.isnan(converted.loc[0, "order_value"])


def test_models_before_dec_2026_are_read_as_dollar_models():
    assert model_currency(ReliabilityModel(None, {})) == "USD"
    assert model_currency(ReliabilityModel(None, {"value_currency": "inr"})) == "INR"


def test_same_order_in_rupees_or_dollars_gets_the_same_risk():
    model = ReliabilityModel.load()
    if model is None:
        pytest.skip("no trained model")
    from app.services.analytics.reliability_ml import predict_all
    in_inr = orders_frame([_po(83_000.0 * k, "INR", day=k) for k in range(1, 7)])
    in_usd = orders_frame([_po(1_000.0 * k, "USD", day=k) for k in range(1, 7)])
    a = predict_all(model, ["S1"], in_inr)["S1"]["late_probability"]
    b = predict_all(model, ["S1"], in_usd)["S1"]["late_probability"]
    assert a == pytest.approx(b)


# ---- segment-aware bands ---------------------------------------------------------------------

class _Fixed:
    def __init__(self, late):
        self.late = late

    def predict_proba(self, x):
        return np.column_stack([1 - np.full(len(x), self.late), np.full(len(x), self.late)])


def test_segment_threshold_applies_only_when_the_segment_is_known():
    meta = {"feature_columns": ["prior_count", "fulfil_via"], "risk_bands": {"medium": 0.15, "high": 0.30},
            "segment_thresholds": {"Direct Drop": 0.10}, "model_version": "t", "model_name": "t", "trained_on": "t"}
    model = ReliabilityModel(_Fixed(0.12), meta)
    history = _orders(ROWS[:2])
    known = model.predict_for_supplier(history, {"scheduled_date": pd.Timestamp("2020-06-01"), "fulfil_via": "Direct Drop"})
    unknown = model.predict_for_supplier(history, {"scheduled_date": pd.Timestamp("2020-06-01")})
    assert known.risk_level == "high"       # 0.12 >= external threshold 0.10
    assert unknown.risk_level == "low"      # 0.12 < overall medium 0.15
