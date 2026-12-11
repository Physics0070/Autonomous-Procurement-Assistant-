"""Time-ordered validation helpers for the supplier risk model.

Shuffled k-fold lets a model learn from later shipments and be judged on earlier ones, which
over-reports accuracy when behaviour drifts over time (the SCMS late rate moves from 0% to 23%
between years). These helpers give expanding-window folds instead: every validation block comes
strictly after its training rows, and training rows whose outcome was not yet known when the
validation block's first decision was made are dropped ("purged").
"""
from __future__ import annotations

import numpy as np
from sklearn.base import BaseEstimator, ClassifierMixin, clone
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression


MIN_TRAIN_POSITIVES = 50


def expanding_window_folds(scheduled, delivered, y, n_splits: int, *, knowledge_gap_days: int = 0,
                           min_train_positives: int = MIN_TRAIN_POSITIVES
                           ) -> list[tuple[np.ndarray, np.ndarray]]:
    """Expanding-window (train, validation) position pairs, oldest validation block first.

    Rows are ordered by ``scheduled`` and cut into ``n_splits + 1`` contiguous blocks; a cut never
    separates rows with the same date. Fold ``k`` trains on blocks ``0..k-1`` and validates on
    block ``k``. A training row is kept only if it was delivered before the first validation
    decision (the block's first scheduled date minus ``knowledge_gap_days``). Folds whose training
    or validation rows hold a single class are skipped, and so are folds with fewer than
    ``min_train_positives`` late rows to learn from (on SCMS the first two blocks hold 25 and 42,
    too few for any candidate to learn). If that leaves nothing, the folds with the most training
    positives are kept rather than none.
    """
    scheduled = np.asarray(scheduled, dtype="datetime64[ns]")
    delivered = np.asarray(delivered, dtype="datetime64[ns]")
    y = np.asarray(y, dtype=int)
    order = np.argsort(scheduled, kind="stable")
    sorted_dates = scheduled[order]
    size = len(order)
    cuts = []
    for k in range(1, n_splits + 1):
        cut = int(round(size * k / (n_splits + 1)))
        # Move the cut forward to the first row with a later date, so no date straddles it.
        cut = int(np.searchsorted(sorted_dates, sorted_dates[min(cut, size - 1)], side="left"))
        if 0 < cut < size and (not cuts or cut > cuts[-1]):
            cuts.append(cut)
    bounds = cuts + [size]
    gap = np.timedelta64(knowledge_gap_days, "D")
    folds = []
    for start, end in zip(bounds[:-1], bounds[1:]):
        val = order[start:end]
        decision_time = sorted_dates[start] - gap
        train = order[:start]
        known = ~np.isnat(delivered[train]) & (delivered[train] < decision_time)
        train = train[known]
        if len(np.unique(y[train])) < 2 or len(np.unique(y[val])) < 2:
            continue
        folds.append((train, val))
    enough = [fold for fold in folds if y[fold[0]].sum() >= min_train_positives]
    return enough or folds[-1:]


class ScoreCalibrator:
    """Maps raw model scores to probabilities: Platt (sigmoid) or isotonic, fitted on held-out scores."""

    def __init__(self, method: str = "sigmoid"):
        if method not in {"sigmoid", "isotonic"}:
            raise ValueError(method)
        self.method = method

    def fit(self, scores, y) -> "ScoreCalibrator":
        scores = np.asarray(scores, dtype=float)
        if self.method == "isotonic":
            self.model_ = IsotonicRegression(y_min=0.0, y_max=1.0, out_of_bounds="clip").fit(scores, y)
        else:
            self.model_ = LogisticRegression(C=1e6, max_iter=1000).fit(scores.reshape(-1, 1), y)
        return self

    def transform(self, scores) -> np.ndarray:
        scores = np.asarray(scores, dtype=float)
        if self.method == "isotonic":
            return np.clip(self.model_.predict(scores), 0.0, 1.0)
        return self.model_.predict_proba(scores.reshape(-1, 1))[:, 1]


class TimeCalibratedClassifier(ClassifierMixin, BaseEstimator):
    """A fitted classifier whose scores pass through a calibrator fitted on later, held-out data.

    ``fit`` refits only the base estimator; the calibrator is kept, because it must come from
    out-of-time predictions, never from the rows the base estimator was fitted on.
    """

    def __init__(self, estimator=None, calibrator: ScoreCalibrator | None = None):
        self.estimator = estimator
        self.calibrator = calibrator

    def fit(self, X, y):
        self.estimator_ = clone(self.estimator).fit(X, y)
        self.classes_ = np.array([0, 1])
        return self

    def _base(self):
        return getattr(self, "estimator_", self.estimator)

    def predict_proba(self, X) -> np.ndarray:
        late = self.calibrator.transform(self._base().predict_proba(X)[:, 1])
        return np.column_stack([1.0 - late, late])

    def predict(self, X) -> np.ndarray:
        return (self.predict_proba(X)[:, 1] >= 0.5).astype(int)
