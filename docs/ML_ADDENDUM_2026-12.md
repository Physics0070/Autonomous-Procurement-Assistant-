# ML addendum, December 2026

This addendum updates the December 2026 report; it does not replace it. Every experiment behind it is in
`backend/ml/experiments/LEDGER.md`, starting from the frozen baseline in `docs/ML_BASELINE.md` (commit `851f9df`, tag
`baseline-2026-12-04`). The plan is `docs/ML_IMPROVEMENT_PLAN.md`.

**Read this first.** The SCMS test period (2014–15) and the HSN and extraction benchmarks have all been looked at
before. The numbers below are **historical benchmarks**, not blind tests. No synthetic data produced any number in the
"After" column.

## Summary table

| Component / metric | Historical | Reproduced | After | Change | Target (stretch / realistic) | Split / n | Status |
|---|---:|---:|---:|---:|---:|---|---|
| Supplier ROC-AUC | 0.832 | 0.8320 | 0.8320 | 0 | 0.88 / 0.83–0.86 | SCMS 2014–15, n=2,545 | UNCHANGED (champion kept; no challenger passed the gate) |
| Supplier PR-AUC | 0.334 | 0.3344 | 0.3344 | 0 | 0.50 / 0.33–0.40 | same | UNCHANGED (candidate F reached 0.391 but failed calibration, see §1) |
| Supplier calibration (Brier) | 0.0985 | 0.0985 | 0.0985 | 0 | — | same | UNCHANGED |
| Precision / recall of "late" at the operating point | 35.8% / 55.3% | 35.8% / 55.3% | 32.0% / 61.5% | −3.8 / +6.2 pp | — | same | CHANGED (trade-off from segment thresholds) |
| False alerts per 100 orders | 13.9 | 13.9 | 18.3 | +4.4 | — | same | CHANGED (inside the 10-per-order-segment budget) |
| External-vendor recall | 0% | 0% | **47.4%** (18 of 38) | +47.4 pp | 75% / >0% at a budget | external vendors, n=1,550 | IMPROVED (precision 14.6%, 6.8 false alerts per 100 orders) |
| Shuffled-CV ROC-AUC | 0.883 | 0.8834 | 0.8834 | — | expected to drop | training years | NOT COMPARABLE: see time-ordered check |
| **Time-ordered ROC-AUC** (new) | — | — | 0.44 / 0.59 / 0.69 | — | — | 3 blocks, 2010-08 → 2013-12 | NEW (the honest within-training estimate) |
| Same INR and USD order, same risk | No (INR read as USD) | — | Yes | fixed | — | unit tests | IMPROVED (bug fix) |
| HSN text top-1 | 54.1% | 54.1% | **67.1%** | +13.0 pp | — | 85 test items | IMPROVED |
| HSN text top-1 | 27.6% | 27.6% | **40.8%** | +13.2 pp (CI +10.4 to +16.3) | — | 750 labelled items | IMPROVED |
| HSN Recall@30 (shortlist) | 79.6% | 79.6% | **83.3%** | +3.7 pp | 95% / 88–92% | 750 labelled items | IMPROVED (below the realistic range) |
| HSN Recall@30 (shortlist) | 97.6% | 97.6% | 98.8% | +1.2 pp | — | 85 test items | IMPROVED |
| HSN heading accuracy with the model | 98.8% / 94.0% | not rerun | not rerun | — | 95% | 85 / 100 items | NOT RUN (needs paced provider calls) |
| OCR figure recall, scans + photos | 80.1% (tune, 28 Nov script) | 70.2% (tune, stricter script) | 70.2% | 0 | 96% scanned fields / 92–94% | 45 tune documents | UNCHANGED (denoise and adaptive threshold both lower recall; §4) |
| Extraction, all 130 generated quotations | 98.1% | 98.0% | 98.0% | 0 | — | all | UNCHANGED (no extraction change shipped) |
| ARV quantity WAPE | 29.8% | 29.8% | 29.8% | 0% relative | 22% | 12 cut-offs | UNCHANGED (TSB and tuned Croston did not help) |
| HRDT quantity WAPE | 54.8% | 54.8% | 54.8% | 0% relative | 40% | 12 cut-offs | UNCHANGED |
| Order value WAPE | 30.7% | 30.7% | 30.7% | 0% relative | 23% | 12 cut-offs | UNCHANGED |
| Shipment count WAPE | 21.0% | **21.4%** | 21.4% | 0% relative | 15% | 12 cut-offs | UNCHANGED (21.0% does not reproduce, see `ML_BASELINE.md`) |
| Price errors P / R | 0.75 / 1.00 | 0.75 / 1.00 | 0.75 / 1.00 | 0 | 0.90 / 0.98 | later 150 quotes | NOT RUN (team-injected errors; not tuned further) |
| Real quotations / handwriting | 96.6–96.9% / 56–67% | not rerun | not rerun | — | 99% / 85% | 16 / 2 documents | NOT RUN (needs real documents, see §6) |

## 1. Supplier risk (phases 1, 3 and 6)

**Shuffled cross-validation was flattering the model.** Expanding-window folds use only shipments delivered before
each validation block starts, with a 30-day gap. The shipped random forest scores ROC-AUC **0.44, 0.59 and 0.69** on the
three blocks, against 0.883 on shuffled folds. The model ranks 2014–15 well (0.832) but would not have ranked
2010–2012 well. The report now prints this check next to the shuffled numbers (`ml/artifacts/evaluation_report.md`,
"Time-ordered check of the selected model").

**Challengers tried and rejected** (gate: AUC −0.01, ECE +0.005):
- Model choice by time-ordered CV picks logistic regression: test ROC-AUC 0.808. Rejected.
- Fold-model ensemble: 0.775. Rejected.
- Eight extra point-in-time history features with RF (candidate F): PR-AUC 0.334 → **0.391**, ROC-AUC 0.831, the same
  across seeds 42, 117 and 2026. Its calibration error (ECE) was 0.083 against 0.024, so it failed the gate. It is
  documented as the best ranker found, not shipped.

**Accepted: per-segment alert budgets.** The old single threshold never flagged an external vendor, because only 2.5%
of their 2014–15 orders were late, against 6.6% in training. Each fulfilment segment with at least 20 late rows in
training now gets the lowest threshold that keeps false alerts at or below 0.10 per order on out-of-fold scores:
Direct Drop 0.128, From RDC 0.287. On test:

| | Before | After |
|---|---:|---:|
| External vendors: late shipments caught | 0 of 38 | **18 of 38** |
| External vendors: precision / false alerts per 100 orders | — / 0 | 14.6% / 6.8 |
| All shipments: precision / recall | 35.8% / 55.3% | 32.0% / 61.5% |
| All shipments: false alerts per 100 orders | 13.9 | 18.3 |
| ROC-AUC / Brier | 0.832 / 0.0985 | 0.832 / 0.0985 (same model) |

**Limitation:** Indian purchase orders rarely record the fulfilment route, so in the app most orders still use the
overall threshold. The segment rule helps where the route is known.

## 2. Currency fix (phase 2)

The SCMS model was trained on USD order values, but the app passed INR amounts, so every Indian order looked about 83×
larger than it was. Orders are now converted to the model's currency before scoring (`reliability_ml.in_currency`).
An unknown currency becomes "missing" rather than a wrong value. A test checks that the same order in INR and in USD
gets the same risk.

## 3. HSN shortlist (phase 4)

BM25 replaced TF-IDF as the shortlist ranker, with TF-IDF breaking ties. It was chosen on the 29 dev items only: 55.2%
top-1, against 37.9% for TF-IDF and 48.3% for rank fusion. Full table: `ml/artifacts/hsn_evaluation.md`, "Third
change". Latency is unchanged at about 8 ms per item. Dense embeddings were not tried, because no embedding model is
installed and none was downloaded.

**Data note:** 7 of the 750 labelled items also appear in the 114-item benchmark. That does not affect the BM25
numbers, which use no labelled examples. It does affect the no-model fallback ("closest labelled item"), which
`python -m ml.hsn dev test` reports at 72.9% on test.

## 4. OCR clean-up (phase 5)

The 28 Nov round had already compared deskewing, CLAHE contrast, lighting flattening and upscaling, and adopted
"shrink; flatten lighting on photos". This round tried the plan's two remaining clean-ups on top of that: denoising
(non-local means, and a 3×3 median) and adaptive thresholding. The measure is figure recall, with no AI calls, using
RapidOCR on the 45 tune documents (`ml/experiments/ocr_preprocess.py`).

| Variant (tune, 45 scans + photos) | All | Scans | Photos |
|---|---:|---:|---:|
| **current (shrink; flatten photos)** | **70.2%** | **72.4%** | **67.8%** |
| + non-local-means denoise | 69.8% | 71.9% | 67.5% |
| + median 3×3 | 62.0% | 69.9% | 53.3% |
| + adaptive threshold | 55.1% | 62.2% | 47.3% |

None beat the current clean-up, so **nothing changed** and the locked split was not opened. This script matches figures
more strictly than the 28 Nov script: it also counts CGST, SGST and IGST, and needs an exact two-decimal or integer
match. So its 70.2% is **not comparable** to that round's 80.1%; only the comparison between variants within this table
means anything.

## 5. Forecasting (phase 7)

TSB, Croston with α tuned per cut-off, and TSB with α and β tuned were each added to the forecaster's pool of methods.
The tuning used only the months before each cut-off. Each method alone was no better than Croston-SBA (α 0.1) on any
series; ARV, for example, scored 30.2–30.5% against 29.8%. With them in the pool, the app's chosen-method WAPE stayed
29.8 / 54.8 / 30.7 / 21.4%. Rule fixed before the run: average gain and no series worse by more than 1 point. **No
change shipped.** HRDT (54.8%) remains poor; the series is lumpy and the data cannot support the 40% target.

## 6. Synthetic data and real data (phases 8 and 9)

- **Provenance.** The four untracked root files are byte-identical copies of committed data:
  - `late_delivery_dataset_4000.csv` is `ml/data/india/late_delivery_orders.csv`.
  - `hsn_dataset_700.csv` is `hsn_labelled.csv`. It has 750 rows, despite its name.
  - `price_anomaly_dataset_560.csv` is `price_history.csv`.
  - `price_anomaly_labelled_quotes.csv` is `price_quotes_labelled.csv`.
- **Leakage audit of the synthetic late-delivery file:**
  - `supplier_prior_orders` equals the count of the supplier's deliveries strictly before the order date, on all 4,000 rows.
  - `supplier_prior_late_rate` is exactly (late + 1)/(n + 6) over those deliveries.
  - `supplier_late_in_last10` reproduces on 98.5% of rows under the same rule. The other 62 rows are off by ±1 in both directions. Counting the row's own outcome matches worse (77.8%).
  - **No own-outcome leakage was found.** The file stays a stress/demo set and produces no headline number.
- **Augmentation was not run.** The synthetic orders (2024–25, suppliers SUP01–SUP14, INR) share no suppliers or dates with SCMS (2006–15, USD). Mixing them would mean shifting dates and inventing a link between the two sources.
- **Real data still needed:**
  - 30–50 real Indian quotations, labelled by someone who does not tune the extractor.
  - 20+ handwritten quotations.
  - Real purchase orders with delivery dates from one or two SMEs. This is the only route to an honest Indian
    late-delivery number.

  The team has to collect these; no code change can stand in for them.

## 7. The team's synthetic suite (checked 6 Dec)

`Autonomous-Procurement-Assistant/backend/ml/data/synthetic` (generated at commit `851f9df`, seed 42, about 920 MB). I
re-ran the checks that matter on real test data, after fixing the two flaws the suite's own report admits: the
down-weighting is now applied directly to the random forest, and no run is chosen on a leaked validation score.

| Use | Real-only | With synthetic | Verdict |
|---|---:|---:|---|
| Supplier risk ROC-AUC, SCMS 2014–15 (3 seeds; 0.25–2× synthetic rows; weight 1 or 0.35) | 0.830 | 0.819–0.830 | No gain. Every 95% CI of the change includes or lies below 0 |
| HSN top-1, 312 labelled items the generator never used | 42.6% | 42.6% | No gain (Recall@30 83.7% → 85.9%) |
| HSN top-1, 85 test items | 67.1% | 68.2% | Noise (CI −8 to +11 points) |
| HSN top-1, all 750 labelled items | 40.8% | 57.7% | **Leakage**, not a gain: the generator built its text from 434 of these items |
| Price errors (150 later quotes): learned detector | P 0.86 / R 0.95 | F1 0.87–0.94, no consistent direction | No evidence of gain; 50 validation quotes are too few to choose a mix |
| Forecasting, quotation reading | — | — | Cannot change: neither learns from pooled training data |

The synthetic suite is useful for stress tests and demos (bad scans, handwriting stand-ins, near-duplicate products).
It does not raise any headline score and must not be reported as one. Scripts: `ml/experiments/synthetic_augmentation.py`,
`ml/experiments/synthetic_hsn.py`.

A risk model trained **only** on synthetic orders (8 Dec, no real rows) is worse on the real 2014–15 test: random
forest 0.830 → 0.769 (7,779 synthetic rows) and 0.788 (all 25,734), every 95% CI below 0; logistic regression
0.808 → 0.351–0.505, no better than chance. Script: `ml/experiments/synthetic_only.py` (ledger row 17).

## 8. Follow-up checks (11 Dec)

| Check | Result | Decision |
|---|---|---|
| Candidate F recalibrated with the champion recipe (v3 RF, shuffled-CV calibration, segment budgets), rule fixed before the run, seeds 42/117/2026 | Validation PR-AUC 0.499 → 0.525; test PR-AUC 0.331 → 0.387 (CI of change above 0 on every seed), ROC-AUC 0.833; ECE 0.0234 → 0.0309 against a limit of 0.0284; external vendors caught 47% → 5% | **Rejected**: fails the ECE gate and loses the external-vendor gain. No other calibrator tried, to avoid choosing on the test period |
| HSN with the model, 150 random items of the 750 (seed 7), BM25 shortlist, labelled examples off | Top-1 **91.3%** (95% CI 85.7–94.9%), all 150 answered by the model; text alone 44.0% on the same items; right heading in the shortlist 84.7%, model right on 95.3% of those | Re-measured; replaces the 20 Nov 94% on 100 items (sample not saved, agrees within ±5 points) |
| Provider retries after rate limits and outages (10 Dec: most Gemini image reads failed after one retry) | Up to 2 retries; wait read from the error text when there is no Retry-After header; daily quotas fail at once so the next vendor answers; pause held outside the call cap | **Accepted** (reliability fix; 7 tests; suite 8,609 passed, 60 skipped) |

Scripts: `ml/experiments/recalibrate_f.py`, `ml/experiments/hsn_llm_750.py` (ledger rows 18–20).

## Reproduce

From `backend/`:
- `python -m ml.train_reliability --output <dir>`
- `python -m ml.experiments.supplier_ablation`
- `python -m ml.experiments.hsn_hybrid`
- `python -m ml.experiments.ocr_preprocess`
- `python -m ml.experiments.forecast_bakeoff`
- `python -m ml.validate_numbers`
- `pytest`
