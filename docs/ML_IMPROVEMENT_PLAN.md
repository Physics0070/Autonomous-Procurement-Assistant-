# ML Betterment Plan — Autonomous Procurement Assistant

Drafted 4 December 2026. It combines the two master prompts
(`Procurement_Assistant_ML_Improvement_Prompt.md`, `Procurement_Data_Generation_Master_Prompt.md`), the LLM council
verdict (`council-report-2026-12-04.html`) and the review by a second model. **This is a plan. No number in it has been
measured yet**, except the "Now" column, which comes from `backend/ml/artifacts/`.

## 1. Goal

Make the existing models **genuinely better and more trustworthy**, and prove every change on data the change never saw.
Three different things can be "improved", and this plan keeps them apart:

| Objective | Meaning | How it is shown |
|---|---|---|
| Better model | Better predictions | Same untouched test set, old vs new model, with confidence intervals |
| Better evaluation | Numbers you can trust (may go *down*) | Corrected method, old and new figures side by side |
| Better real-world reliability | Works on Indian SME data in the app | Training–serving fixes, tests, small real Indian benchmarks |

Out of scope: new screens, agents, features or UI changes.

## 2. Ground rules

1. **Freeze first.** Before any change, tag the commit and copy `backend/ml/artifacts/` to `artifacts/baseline_2026-12-04/`.
   The current model stays as the fallback.
2. **Work on a branch** (`ml-betterment`). Merge only changes that pass their gate (section 5).
3. **No tuning on the test set.** Choose on validation folds; look at the test set once per accepted change.
   The 2014–15 SCMS test set has already been inspected, so new results on it are a *historical benchmark*, not blind proof.
4. **Synthetic data never produces a headline number.** It may be used for training augmentation, stress tests and demos.
   A gain counts only when it is measured on real held-out data. Real and synthetic results never share a table.
5. **Report everything.** Report regressions, failed experiments and "no gain" results, with counts (n) and intervals.
   Show counts, not just percentages, on tiny sets (38 late external shipments, 2 handwritten documents).
6. **Do not edit the December report.** Every change goes into a dated addendum, `docs/ML_ADDENDUM_2026-12.md`.
7. **Viva rule.** Every accepted change must be explainable on a whiteboard by the team member who owns it.

## 3. Current numbers and realistic expectations

"Realistic" is a judgement about what the data can support. It is a hypothesis to test, not a promise.

| Component / metric | Now | Prompt stretch target | Realistic range to test | Why |
|---|---:|---:|---|---|
| Supplier ROC-AUC (SCMS 2014–15) | 0.832 | 0.88 | 0.83–0.86 | Limited signal in 10 history features; better features and boosting may add a little |
| Supplier PR-AUC | 0.334 | 0.50 | 0.33–0.40 | Rare positives, regime shifts by year |
| Shuffled-CV ROC-AUC | 0.883 | — | Expected to **drop** toward test | Shuffled folds use future shipments to judge past ones |
| External-vendor recall | 0% (≈38 late of 1,550) | 75% | Above 0% at an **agreed false-alert budget** | Wrong threshold and a prevalence shift (6.6% → 2.5%) |
| RDC ROC-AUC | 0.562 | 0.70 | Investigate first | One supplier key; signal may not exist |
| Price-error P / R (later 150) | 0.75 / 1.00 | 0.90 / 0.98 | Fewer false flags at the same recall | Team-injected errors: a controlled stress benchmark, not real-world validation |
| HSN Recall@30 | 79.6% | 95% | ~88–92% | Hybrid retrieval is the clearest technical win |
| HSN heading accuracy (LLM) | 91.2% | 95% | Rises only if retrieval recall rises | The LLM can only pick from the shortlist |
| Scanned PDF fields (generated) | 89.6% | 96% | ~92–94% | Deskew, contrast and denoise before OCR |
| Real quotation fields (16 docs) | 96.6–96.9% | 99% | Hold; expand the benchmark | 16 documents cannot show a 2-point gain |
| Handwriting (2 docs) | 56–67% | 85% | Not measurable yet | Needs about 20+ real handwritten quotations |
| HRDT forecast WAPE | 54.8% | 40% | Test TSB / tuned Croston | Sparse, lumpy series |
| ARV / order value / shipments WAPE | 29.8 / 30.7 / 21.0% | 22 / 23 / 15% | Small gains at best | Already reasonable for monthly totals |

## 4. Phases

Two tracks are planned. The **core track** (phases 0–4) takes about 1 week and is enough for the viva.
The **extended track** (phases 5–9) takes about 3 more weeks and runs only if time allows. Each phase ends with an
entry in the experiment ledger, `backend/ml/experiments/LEDGER.md`, and a checklist row.

### Phase 0 — Freeze and reproduce the baseline (½ day)

- Tag `baseline-2026-12-04` and copy the artifacts.
- Rerun `python -m ml.validate_numbers`, `python -m ml.train_reliability` (into a temporary directory),
  `python -m ml.price_errors_eval`, `python -m ml.hsn dev test`, `python -m ml.extraction_benchmark --split all`.
- Record in `docs/ML_BASELINE.md`: the commit, dataset SHA-256 hashes, seeds, thresholds, and each number reproduced
  vs reported. List any differences.
- **Done when** every "Now" figure above is reproduced, or the difference is explained.

### Phase 1 — Correct the supplier evaluation (1 day) · *highest priority*

- `ml/train_reliability.py:147`: replace shuffled `StratifiedKFold` with **expanding-window time-ordered folds**,
  for example train ≤2009 → validate 2010, ≤2010 → 2011, … ≤2012 → 2013. Use those folds for model selection,
  calibration and the threshold.
- Keep the 2014–15 test period untouched.
- Report: old CV vs new CV, test results for the old model vs the model retrained with the new folds,
  a per-year breakdown, and bootstrap 95% CIs.
- Add tests (`tests/test_reliability_temporal.py`):
  - no validation fold contains rows scheduled before its training rows end;
  - changing future outcomes does not change past features (leakage perturbation test).
- **Done when** the new CV number is reported honestly, even if it is lower, and the tests pass.

### Phase 2 — Fix training–serving mismatch (1 day) · *a real defect, found 4 Dec*

Found in `app/services/analytics/reliability_ml.py`:

- line 51: `order_value` takes `pricing.total` in **INR**, but the model was trained on SCMS values in **USD**, so
  `log_order_value` is shifted by about ln(83) ≈ 4.4 for every Indian order;
- lines 53–54 and 75: `shipment_mode` and `fulfil_via` are almost always `"unknown"`, a category the model never saw
  in training.

Fix options. Pick one with the team and document it:

- (a) Replace absolute value and quantity with **relative** features, i.e. the order relative to the same supplier's
  median, which do not depend on currency.
- (b) Convert INR → USD at a documented point-in-time rate.
- (c) Train with "unknown" as a real category, so missing mode/fulfilment is handled the same way in training and in
  the app.

Option (a) together with (c) is recommended.

Add a **parity test**: the same order must give the same feature vector through `ml.features` (training) and through
`reliability_ml.orders_frame` (app).

**Done when** the parity test passes and the app's risk scores for Indian orders no longer depend on currency scale.

### Phase 3 — Per-segment operating points (½ day)

- From the validation folds of phase 1, plot precision, recall and **false alerts per 100 orders** against the
  threshold, separately for external vendors and for RDC.
- Choose each segment's threshold with an explicit rule, decided *before* looking at the test set. Example:
  "maximise recall with at most 10 false alerts per 100 orders".
- Report test results at that threshold: a confusion matrix, an alert rate, and a CI on recall.
  With about 38 positives the interval will be wide; say so.
- Keep the high-recall screening threshold as a separate, labelled operating point.
- **Done when** external recall is above 0% with an alert rate the team can defend, or the report explains why no
  threshold works.

### Phase 4 — Hybrid HSN retrieval (2 days)

- In `ml/hsn.py`, keep the char + word TF-IDF shortlist (`SHORTLIST_SIZE = 30`) and add:
  - **BM25** over the same heading documents (`rank-bm25`, pure Python);
  - optionally a **small embedding model** (`BAAI/bge-small-en-v1.5` or `intfloat/e5-small-v2`, about 130 MB,
    CPU only) behind an import guard, falling back to TF-IDF when it is not installed;
  - **reciprocal rank fusion** of the rankings.
- Grow the abbreviation list on the **29 dev items only**. Measure on the 85 test items once.
- Report Top-1/3/5, Recall@5/10/30 and latency for TF-IDF, BM25, embeddings and the hybrid.
  Then rerun the LLM stage on the best shortlist.
- Build a **second, independent HSN test set**: about 150 new items, written and checked against the official master by a
  team member who did not tune. Use `hsn_dataset_700.csv` only after checking its labels and removing near-duplicates
  of the test items.
- **Done when** the comparison table exists. Merge the hybrid only if it beats TF-IDF on Recall@30 without a latency
  problem.

**End of core track:** write `docs/ML_ADDENDUM_2026-12.md` with before/after tables in the format of section 6,
then run the full test suite.

### Phase 5 — OCR preprocessing for scans and photos (3 days)

- In the existing extraction path, try deskew, adaptive contrast (CLAHE), light denoising and adaptive thresholding.
  Try each step on its own, then together.
- Choose on the `tune` split (`python -m ml.extraction_benchmark --split tune`) and confirm once on `locked`.
- Report per format: digital PDF and Excel must not regress; scans and photos should improve.
  Report monetary-field exact match separately.
- RapidOCR or PaddleOCR only if Tesseract-free CPU install is simple; otherwise record it as blocked.

### Phase 6 — Supplier features and model bake-off (3–4 days)

Add point-in-time features, each computed only from outcomes known before the order:

- smoothed (empirical-Bayes) on-time rate;
- 90- and 180-day late rates;
- recency-weighted delay;
- consecutive late deliveries;
- the order relative to the supplier's median order.

Run an ablation: baseline → corrected CV → plus history features → plus model change. Compare Random Forest (tuned),
logistic regression, HistGradientBoosting and CatBoost, with a bounded search (about 30 trials, on validation folds
only), Platt vs isotonic calibration, and 3 seeds. Promote a challenger only if validation PR-AUC improves and
calibration does not get worse. Investigate RDC separately: if no feature separates it, say so.

### Phase 7 — Forecasting backtest (2 days)

- `ml/forecast.py` has Croston-SBA, mean of the last 12, linear trend and seasonal naive.
  Add **TSB** and **Croston with α tuned on rolling origins**. Add ADIDA only if time allows.
- Use the same origins, horizons and series for every method. Report WAPE, MAE, bias and interval coverage
  for the four historical series. Report periods with a zero denominator separately.

### Phase 8 — Synthetic data, used correctly (3–4 days, optional)

- **Audit `late_delivery_dataset_4000.csv` first**: check whether `supplier_prior_late_rate` and
  `supplier_late_in_last10` include the row's own outcome, and record the generator, seed and provenance. If the
  provenance is unknown, keep it as demo data only.
- Synthetic data for augmentation is allowed only in the tasks where it is known to help: HSN paraphrases
  (with verified labels), product-matching hard negatives, and degraded scans for OCR.
- Run a **real-only vs real + synthetic** comparison at 0.25×, 0.5× and 1× synthetic.
  Score every run on real held-out data only. "No gain" is a valid, reportable result.
- Price errors: keep the team's injected errors as a *stress benchmark*. Price-anomaly precision cannot be called
  real-world accuracy until there are independently labelled real errors.

### Phase 9 — Real Indian evaluation data (ongoing, highest long-term value)

- Collect 30–50 real Indian quotations (from shops, college procurement, family businesses), with consent and with
  identifiers removed. Labels must come from someone other than the person who tunes the extractor.
- Collect 20+ handwritten quotations for a real handwriting benchmark.
- Collect real POs with delivery dates from one or two SMEs, if any will share them. This is the only route to an honest
  *Indian* late-delivery number.

## 5. Acceptance gate for every change

A change is merged only if all of these hold:

1. It improves the **validation** metric chosen before the experiment.
2. On the test or locked split, it shows no regression beyond tolerance.
   Tolerances: AUC −0.01, field accuracy −0.5 pp, calibration ECE +0.005, latency +20%.
3. The existing suite passes: `pytest` from `backend/`, currently 8,587 passed and 60 skipped.
4. The API response shapes are unchanged.
5. It has an entry in the ledger and a row in the addendum.

If the results are mixed, keep the current model and document the challenger.

## 6. Reporting format (addendum)

| Component / metric | Historical | Reproduced | After | Change | Target | Split / n | Status |
|---|---:|---:|---:|---:|---:|---|---|

Status is one of IMPROVED, UNCHANGED, REGRESSED, NOT RUN or NOT COMPARABLE, with a reason.
Percentages change in percentage points. Report WAPE as a relative error reduction.

## 7. Team split (4 members)

The member names are placeholders; assign them.

| Member | Owns | Must be able to explain in the viva |
|---|---|---|
| A | Phases 1 + 3: temporal CV, thresholds | Why shuffled CV over-reports; precision/recall/false-alert trade-off |
| B | Phase 2 + 6: training–serving fix, features | The INR/USD bug; point-in-time features; leakage |
| C | Phase 4: HSN retrieval | TF-IDF vs BM25 vs embeddings; reciprocal rank fusion; Recall@K |
| D | Phase 5 + 7 + 9: OCR, forecasting, real data | Preprocessing steps; Croston vs TSB; why 16 or 2 documents limit claims |

## 8. Schedule

| Day | Work |
|---|---|
| 1 | Phase 0, start Phase 1 |
| 2 | Finish Phase 1, Phase 2 |
| 3 | Phase 3, start Phase 4 |
| 4–5 | Finish Phase 4, write the addendum, full regression, viva dry run |
| Week 2–4 (optional) | Phases 5–8; Phase 9 runs alongside |

## 9. What this plan will not do

- Claim Indian SME delivery accuracy from SCMS results.
- Report any number trained and tested on generated data as performance.
- Add features, screens, agents or paid services.
- Overwrite the December report or the baseline artifacts.
