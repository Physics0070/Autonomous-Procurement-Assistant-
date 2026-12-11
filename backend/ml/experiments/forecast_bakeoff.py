"""Phase 7 (Dec 2026): TSB and a self-tuned Croston against the methods the forecaster already has.

Same backtest as `ml.validate_numbers.forecasts`: four real SCMS series, twelve cut-off months each, three-month totals,
WAPE. Any tuning happens inside each cut-off, on the months before it (rolling-origin on the training window only), so
the scored months are never used to pick a parameter.

Decision rule, fixed before the run: a new candidate joins the app's method pool only if the app's chosen-method WAPE
improves on average over the four series and no series gets worse by more than 1 point.

Usage (from backend/):  python -m ml.experiments.forecast_bakeoff
"""
from __future__ import annotations

import json
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import pandas as pd

from ml import forecast as fc
from ml.forecast import _croston_sba, forecast_demand, wape

RESULTS = Path(__file__).resolve().parent / "results" / "forecast_bakeoff.json"
ALPHAS = [0.05, 0.1, 0.2, 0.3]


def tsb(history: np.ndarray, steps: int, alpha: float = 0.1, beta: float = 0.1) -> np.ndarray:
    """Teunter-Syntetos-Babai: smooths the chance of an order every month (so demand that stops decays) and the order size."""
    history = np.asarray(history, dtype=float)
    orders = np.flatnonzero(history > 0)
    if len(orders) == 0:
        return np.zeros(steps)
    p, z = float(len(orders) / len(history)), float(history[orders[0]])
    for value in history[orders[0]:]:
        if value > 0:
            p += beta * (1 - p)
            z += alpha * (value - z)
        else:
            p += beta * (0 - p)
    return np.full(steps, p * z)


def _inner_choice(history: np.ndarray, method, grid) -> dict:
    """Parameter with the lowest WAPE over three earlier 3-month windows of this history only."""
    best, best_error = grid[0], np.inf
    for params in grid:
        errors = [wape(history[o:o + 3], method(history[:o], 3, **params))
                  for o in (len(history) - 3, len(history) - 6, len(history) - 9) if o >= 6]
        error = np.mean(errors) if errors else np.inf
        if error < best_error:
            best, best_error = params, error
    return best


def croston_tuned(history: np.ndarray, steps: int) -> np.ndarray:
    return _croston_sba(history, steps, **_inner_choice(history, _croston_sba, [{"alpha": a} for a in ALPHAS]))


def tsb_tuned(history: np.ndarray, steps: int) -> np.ndarray:
    grid = [{"alpha": a, "beta": b} for a in ALPHAS for b in ALPHAS]
    return tsb(history, steps, **_inner_choice(history, tsb, grid))


NEW = {"tsb": tsb, "croston_tuned": croston_tuned, "tsb_tuned": tsb_tuned}


@contextmanager
def pool(extra: dict):
    saved = dict(fc._METHODS)
    fc._METHODS.update(extra)
    try:
        yield
    finally:
        fc._METHODS.clear()
        fc._METHODS.update(saved)


def _series() -> dict:
    from ml.validate_numbers import load_scms, monthly_series

    scms = load_scms()
    scms = scms[scms["scheduled_date"] < "2015-09-01"]
    out = {f"{g} quantity": monthly_series(rows["scheduled_date"], rows["quantity"]).to_numpy(float)
           for g, rows in scms.groupby("product_group") if g in ("ARV", "HRDT")}
    out["all shipments, order value"] = monthly_series(scms["scheduled_date"], scms["order_value"]).to_numpy(float)
    out["all shipments, count"] = monthly_series(scms["scheduled_date"], np.ones(len(scms))).to_numpy(float)
    return out


def _app_error(values: np.ndarray, end: int, extra: dict) -> tuple[float, str]:
    with pool(extra):
        result = forecast_demand(pd.Series(values[:end], index=pd.date_range("2000-01-01", periods=end, freq="MS")), horizon=3)
    predicted = np.array([p["quantity"] for p in result["forecast"]])
    return wape(values[end:end + 3], predicted), result["method"]


def main() -> int:
    pools = {"current pool": {}, **{f"pool + {name}": {name: NEW[name]} for name in NEW}, "pool + all three": NEW}
    report = {}
    for name, values in _series().items():
        ends = list(range(len(values) - 36, len(values) - 2, 3))
        single = {m: round(100 * float(np.mean([wape(values[e:e + 3], f(values[:e], 3)) for e in ends])), 1)
                  for m, f in {"croston_sba (alpha 0.1)": _croston_sba, **NEW}.items()}
        app = {}
        for label, extra in pools.items():
            runs = [_app_error(values, e, extra) for e in ends]
            app[label] = {"wape_pct": round(100 * float(np.mean([r[0] for r in runs])), 1),
                          "methods_chosen": pd.Series([r[1] for r in runs]).value_counts().to_dict()}
        report[name] = {"cutoffs": len(ends), "single_method_wape_pct": single, "app_chosen": app}

    decision = {}
    base = [report[s]["app_chosen"]["current pool"]["wape_pct"] for s in report]
    for label in pools:
        if label == "current pool":
            continue
        new = [report[s]["app_chosen"][label]["wape_pct"] for s in report]
        decision[label] = {"mean_change_pts": round(float(np.mean(new) - np.mean(base)), 2),
                           "worst_series_change_pts": round(float(max(n - b for n, b in zip(new, base))), 2),
                           "passes": bool(np.mean(new) < np.mean(base) and max(n - b for n, b in zip(new, base)) <= 1.0)}
    output = {"series": report, "decision": decision}
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    RESULTS.write_text(json.dumps(output, indent=2))
    print(json.dumps(output, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
