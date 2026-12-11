# ML baseline (Phase 0), 4 December 2026

This is the frozen starting point for `docs/ML_IMPROVEMENT_PLAN.md`.

## Freeze

- **Commit:** `851f9df85887b8786d6e2b473f74fc4052eb93b2`, tagged `baseline-2026-12-04`. Work continues on the
  `ml-betterment` branch.
- **Artifacts:** `backend/ml/artifacts/` has been copied unchanged to `backend/ml/artifacts_baseline_2026-12-04/`.
  The shipped model `reliability-scms-20260920` stays as the fallback.
- **Environment:** Python 3.12.9 in `backend/.venv`, scikit-learn 1.9.1, pandas 2.2.3, OpenCV 5.0.0.

## Dataset hashes (SHA-256)

| File (`backend/ml/data/`) | SHA-256 |
|---|---|
| `SCMS_Delivery_History_Dataset.csv` | `918b992dd3e8d4b64d2a727b2c4ea607603d0c58f19484e73f7b78528c6a8673` |
| `india/hsn_benchmark.csv` | `071536d8c149f79775a169db1941b772a2a22c63cfd912b7921b1f1167f60a0d` |
| `india/hsn_labelled.csv` | `e7eef4acdca5ece311510ba17f07dfc3c6be0d3372bd7b609b39d5bfb44fc7b6` |
| `india/price_history.csv` | `905fa449bb45c4e245d16e663f8cb40ec4b873606e9b17329afcb2688cb0bc70` |
| `india/price_quotes_labelled.csv` | `3cfcff0c535e140c32f7071c2c4b738e96aa5aa2566b8052d3eb219bc99c791a` |
| `india/late_delivery_orders.csv` | `7627931195d701d1357ccfb4559dbe8de9e0d744337f68e9f1f380fc5156eb32` |

## Reproduced numbers

All commands are run from `backend/` with `.venv/Scripts/python.exe`.

| Metric | Historical (reported) | Reproduced 4 Dec | Command | Note |
|---|---:|---:|---|---|
| Supplier ROC-AUC, test 2014–15 (n=2,545) | 0.832 | **0.8320** | `python -m ml.train_reliability --output <tmp>` | Identical, seed 42 |
| Supplier PR-AUC | 0.3344 | **0.3344** | same | |
| Precision / recall @ 0.2906 | 35.8% / 55.3% | **35.8% / 55.3%** | same | |
| External ROC-AUC (n=1,550, 38 late) | 0.808 | **0.8078** | same | |
| External recall @ 0.2906 | 0% | **0%** | same | |
| Shuffled-CV ROC-AUC / PR-AUC (RF) | 0.883 / 0.513 | **0.8834 / 0.5127** | same | |
| Prior on-time-rate baseline ROC-AUC | 0.761 | **0.7609** | same | |
| Price errors, later 150: P / R | 0.75 / 1.00 | **0.75 / 1.00** | `python -m ml.price_errors_eval` | |
| ARV quantity WAPE (12 cut-offs) | 29.8% | **29.8%** | `python -m ml.validate_numbers` | |
| HRDT quantity WAPE | 54.8% | **54.8%** | same | |
| Order value WAPE | 30.7% | **30.7%** | same | |
| Shipment count WAPE | 21.0% | **21.4%** | same | **Discrepancy:** the 21.0% figure in the master prompt does not match the current code. 21.4% is used as the baseline |
| HSN text-only top-1, 85 test items | 54.1% | 54.1% (report) | `python -m ml.hsn dev test` | |
| HSN text-only Recall@30, 85 test items | 97.6% | **97.6%** | same | |
| HSN text-only top-1 / Recall@30, 750-item set | 27.6% / 79.6% | 27.6% / 79.6% (report) | see `ml/artifacts/hsn_evaluation.md` | Reproduced in Phase 4 |
| HSN with LLM, 85 / 100 items | 98.8% / 94.0% | Not rerun | `python -m ml.hsn dev test --llm` | Needs paced free-tier calls |
| Extraction, all 130 generated quotations | 98.1% | **98.0%** | `python -m ml.extraction_benchmark --split all` | 1 grand_total and 1 header value lost on rescoring cached readings; the committed report was left unchanged |
| Extraction, scanned PDF (generated) | 89.6% (older) | **96.8%** (current benchmark) | same | 89.6% is from an older benchmark version; the current figure is the baseline |
| Extraction, photo JPG (generated) | — | **95.0%** | same | |
| Real quotations (16) / handwriting (2) | 96.6–96.9% / 56–67% | Not rerun | `ml/data/quotation_benchmark` | Needs provider calls |

## Limits of the baseline

- The SCMS test period (2014–15) has been examined before, so new results on it are a **historical benchmark**,
  not a blind test. No later SCMS data exists.
- The price-error labels and the HSN benchmark were written by the team.
- Untracked files in the repo root (`late_delivery_dataset_4000.csv`, `hsn_dataset_700.csv`,
  `price_anomaly_dataset_560.csv`, `price_anomaly_labelled_quotes.csv`) have no recorded provenance.
  Phase 8 audits them.
