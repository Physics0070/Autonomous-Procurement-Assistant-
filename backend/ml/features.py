"""Leakage-safe feature engineering for supplier order histories.

Every feature for an order is computed only from the same supplier's orders that
were delivered strictly before the order's knowledge cutoff
(``scheduled_date - KNOWLEDGE_GAP_DAYS`` during training). The late label is never
an input for the order itself.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

ORDER_COLUMNS = ["supplier_key", "scheduled_date", "delivered_date",
                 "order_value", "quantity", "shipment_mode", "fulfil_via"]
NUMERIC_FEATURES = ["has_history", "prior_count", "prior_on_time_rate",
                    "prior_mean_delay_days", "recent_late_rate", "days_since_previous",
                    "log_order_value", "log_quantity"]
CATEGORICAL_FEATURES = ["shipment_mode", "fulfil_via"]
FEATURE_COLUMNS = NUMERIC_FEATURES + CATEGORICAL_FEATURES
KNOWLEDGE_GAP_DAYS = 30
RECENT_WINDOW = 10

# Extra point-in-time history features (Dec 2026). Every one is computed from the same
# supplier's orders delivered before the knowledge cutoff, like the features above, and is
# always computed; a model uses the subset named in its metadata ``feature_columns``.
# The two "vs supplier" features compare an order with the supplier's own earlier orders in log
# terms, so they do not depend on the currency or unit (USD in SCMS, INR in the app).
EXTRA_NUMERIC_FEATURES = ["smoothed_late_rate", "late_rate_90d", "late_rate_180d",
                          "consecutive_late", "delay_std_days", "recency_weighted_delay",
                          "log_value_vs_supplier", "log_quantity_vs_supplier"]
SMOOTHING_PRIOR_RATE = 0.10   # cold-start late rate used by the smoothed rate (prior strength below)
SMOOTHING_STRENGTH = 5.0
RECENCY_ALPHA = 0.3           # weight of the newest delivery in the recency-weighted delay
ALL_COMPUTED_COLUMNS = FEATURE_COLUMNS + EXTRA_NUMERIC_FEATURES

_PRIOR_FEATURES = ["has_history", "prior_count", "prior_on_time_rate",
                   "prior_mean_delay_days", "recent_late_rate", "days_since_previous",
                   "smoothed_late_rate", "late_rate_90d", "late_rate_180d", "consecutive_late",
                   "delay_std_days", "recency_weighted_delay", "prior_mean_log_value",
                   "prior_mean_log_quantity"]
_ONE_DAY = np.timedelta64(1, "D")
_NS = "datetime64[ns]"


def _datetimes(values) -> np.ndarray:
    """Naive (UTC) datetime64[ns] array; timezone-aware input is converted to UTC."""
    parsed = pd.to_datetime(pd.Series(values), utc=True).dt.tz_localize(None)
    return parsed.to_numpy(dtype=_NS)


def _timestamp(value) -> pd.Timestamp:
    stamp = pd.Timestamp(value)
    if stamp is pd.NaT:
        return stamp
    if stamp.tzinfo is not None:
        stamp = stamp.tz_convert("UTC").tz_localize(None)
    return stamp


def _completed_history(history: pd.DataFrame) -> tuple[np.ndarray, ...]:
    """Delivered dates, late flags, delay days, log value and log quantity of orders with both dates known."""
    scheduled = _datetimes(history["scheduled_date"])
    delivered = _datetimes(history["delivered_date"])
    valid = ~(np.isnat(scheduled) | np.isnat(delivered))
    size = len(history)
    log_value = _log_positive(history["order_value"]) if "order_value" in history else np.full(size, np.nan)
    log_quantity = _log_positive(history["quantity"]) if "quantity" in history else np.full(size, np.nan)
    scheduled, delivered = scheduled[valid], delivered[valid]
    late = delivered > scheduled
    delay_days = (delivered - scheduled) / _ONE_DAY
    return delivered, late, delay_days, log_value[valid], log_quantity[valid]


def _log_positive(values) -> np.ndarray:
    """log of positive numbers; zero, negative or missing become NaN (no information)."""
    numbers = pd.to_numeric(pd.Series(values, dtype=object), errors="coerce").to_numpy(float)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(numbers > 0, np.log(np.where(numbers > 0, numbers, 1.0)), np.nan)


def _prefix_nanmean(values: np.ndarray, counts: np.ndarray) -> np.ndarray:
    """Mean of the non-missing values among the first ``count`` entries, per count (NaN if none)."""
    present = ~np.isnan(values)
    sums = np.concatenate(([0.0], np.cumsum(np.where(present, values, 0.0))))
    seen = np.concatenate(([0], np.cumsum(present)))
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(seen[counts] > 0, sums[counts] / np.maximum(seen[counts], 1), np.nan)


def _prior_features(delivered: np.ndarray, late: np.ndarray, delay_days: np.ndarray,
                    log_value: np.ndarray, log_quantity: np.ndarray,
                    cutoffs: np.ndarray) -> dict[str, np.ndarray]:
    """History features for each cutoff, from one supplier's completed orders."""
    size = len(cutoffs)
    out = {name: np.full(size, np.nan) for name in _PRIOR_FEATURES}
    out["has_history"] = np.zeros(size)
    out["prior_count"] = np.zeros(size)
    out["consecutive_late"] = np.zeros(size)
    out["smoothed_late_rate"] = np.full(size, SMOOTHING_PRIOR_RATE)
    if len(delivered) == 0 or size == 0:
        return out

    order = np.argsort(delivered, kind="stable")
    delivered = delivered[order]
    late_sorted = late[order].astype(float)
    delays = delay_days[order]
    late_sum = np.concatenate(([0.0], np.cumsum(late_sorted)))
    delay_sum = np.concatenate(([0.0], np.cumsum(np.clip(delays, 0, None))))
    raw_sum = np.concatenate(([0.0], np.cumsum(delays)))
    raw_sq_sum = np.concatenate(([0.0], np.cumsum(delays * delays)))
    # Length of the run of late deliveries ending at each order, and a recency-weighted delay.
    run = np.zeros(len(late_sorted))
    ewm = np.zeros(len(late_sorted))
    for i, (is_late, delay) in enumerate(zip(late_sorted, np.clip(delays, 0, None))):
        run[i] = (run[i - 1] + 1) if (is_late and i > 0) else float(is_late)
        ewm[i] = delay if i == 0 else RECENCY_ALPHA * delay + (1 - RECENCY_ALPHA) * ewm[i - 1]

    # Number of orders delivered strictly before each cutoff.
    counts = np.searchsorted(delivered, cutoffs, side="left")
    known = counts > 0
    count = counts[known]
    start = np.maximum(count - RECENT_WINDOW, 0)

    out["has_history"] = known.astype(float)
    out["prior_count"] = counts.astype(float)
    out["prior_on_time_rate"][known] = (count - late_sum[count]) / count
    out["prior_mean_delay_days"][known] = delay_sum[count] / count
    out["recent_late_rate"][known] = (late_sum[count] - late_sum[start]) / (count - start)
    out["days_since_previous"][known] = (cutoffs[known] - delivered[count - 1]) / _ONE_DAY
    out["smoothed_late_rate"] = ((late_sum[counts] + SMOOTHING_STRENGTH * SMOOTHING_PRIOR_RATE)
                                 / (counts + SMOOTHING_STRENGTH))
    for days, name in [(90, "late_rate_90d"), (180, "late_rate_180d")]:
        first = np.searchsorted(delivered, cutoffs - np.timedelta64(days, "D"), side="left")
        in_window = counts - first
        has = in_window > 0
        out[name][has] = (late_sum[counts[has]] - late_sum[first[has]]) / in_window[has]
    out["consecutive_late"][known] = run[count - 1]
    two = counts >= 2
    n2 = counts[two]
    mean = raw_sum[n2] / n2
    out["delay_std_days"][two] = np.sqrt(np.maximum(raw_sq_sum[n2] / n2 - mean * mean, 0.0))
    out["recency_weighted_delay"][known] = ewm[count - 1]
    out["prior_mean_log_value"] = _prefix_nanmean(log_value[order], counts)
    out["prior_mean_log_quantity"] = _prefix_nanmean(log_quantity[order], counts)
    return out


def _log_non_negative(values) -> np.ndarray:
    numbers = pd.to_numeric(pd.Series(values, dtype=object), errors="coerce").to_numpy(float)
    return np.log1p(np.maximum(numbers, 0.0))


def _category(values) -> np.ndarray:
    text = pd.Series(values, dtype=object).astype("string").str.strip()
    return text.fillna("unknown").replace("", "unknown").astype(object).to_numpy()


def _assemble(prior: dict[str, np.ndarray], order_value, quantity, shipment_mode,
              fulfil_via, index) -> pd.DataFrame:
    frame = pd.DataFrame(prior, index=index)
    frame["log_order_value"] = _log_non_negative(order_value)
    frame["log_quantity"] = _log_non_negative(quantity)
    frame["log_value_vs_supplier"] = _log_positive(order_value) - frame["prior_mean_log_value"].to_numpy()
    frame["log_quantity_vs_supplier"] = _log_positive(quantity) - frame["prior_mean_log_quantity"].to_numpy()
    frame["shipment_mode"] = _category(shipment_mode)
    frame["fulfil_via"] = _category(fulfil_via)
    return frame[ALL_COMPUTED_COLUMNS]


def build_training_frame(orders: pd.DataFrame) -> pd.DataFrame:
    """Features, label and split keys for every order (same index as ``orders``)."""
    scheduled = _datetimes(orders["scheduled_date"])
    delivered = _datetimes(orders["delivered_date"])
    cutoffs = scheduled - np.timedelta64(KNOWLEDGE_GAP_DAYS, "D")

    prior = {name: np.full(len(orders), np.nan) for name in _PRIOR_FEATURES}
    prior["has_history"][:] = 0.0
    prior["prior_count"][:] = 0.0
    groups = orders.reset_index(drop=True).groupby("supplier_key", sort=False).indices
    for positions in groups.values():
        history = pd.DataFrame({"scheduled_date": scheduled[positions],
                                "delivered_date": delivered[positions],
                                "order_value": orders["order_value"].to_numpy()[positions],
                                "quantity": orders["quantity"].to_numpy()[positions]})
        values = _prior_features(*_completed_history(history), cutoffs[positions])
        for name, column in values.items():
            prior[name][positions] = column

    frame = _assemble(prior, orders["order_value"].to_numpy(), orders["quantity"].to_numpy(),
                      orders["shipment_mode"].to_numpy(), orders["fulfil_via"].to_numpy(),
                      orders.index)
    frame["late"] = delivered > scheduled
    frame["scheduled_date"] = scheduled
    frame["delivered_date"] = delivered  # split keys only (purging), never a feature
    frame["supplier_key"] = orders["supplier_key"].to_numpy()
    return frame


def features_for_order(history: pd.DataFrame, order: dict,
                       as_of: pd.Timestamp | None = None) -> pd.DataFrame:
    """One-row frame of every computed feature for a new order of the supplier in ``history``.

    ``history`` holds that supplier's completed orders (``ORDER_COLUMNS``; may be empty).
    The knowledge cutoff is ``as_of`` when given, else ``scheduled_date - KNOWLEDGE_GAP_DAYS``.
    """
    anchor = _timestamp(as_of if as_of is not None else order.get("scheduled_date"))
    if anchor is pd.NaT:
        raise ValueError("order needs a scheduled_date (or pass as_of)")
    # numpy arithmetic with explicit units (pd.Timedelta(days=...) warns under numpy 2.5).
    cutoffs = np.array([anchor.to_datetime64()]).astype(_NS)
    if as_of is None:
        cutoffs = cutoffs - np.timedelta64(KNOWLEDGE_GAP_DAYS, "D")
    prior = _prior_features(*_completed_history(history), cutoffs)
    return _assemble(prior, [order.get("order_value")], [order.get("quantity")],
                     [order.get("shipment_mode")], [order.get("fulfil_via")], pd.RangeIndex(1))
