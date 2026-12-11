# Build checklist — Phases 3–6

Updated after every task. ✅ done · 🔄 in progress · ⬜ not started · ⚠️ blocked/needs team

| # | Task | Status | Evidence / notes |
|---|---|---|---|
| 1 | MongoDB running | ✅ | `mongod` on 127.0.0.1:27017 |
| 2 | Phase 3 — Gmail ingestion backend (P3.1–P3.6) | ✅ | previous session; in pytest suite |
| 3 | Phase 4 — OpenRouter provider (P4.1), org profile (P4.2) | ✅ | previous session; in pytest suite |
| 4 | Phase 6 — ML package (`backend/ml/`) | ✅ | 32/32 ML tests pass; RF test ROC-AUC 0.83, PR-AUC 0.33 (baseline 0.25) |
| 5 | P4.5 Transport cost column in comparison | ✅ | `transport_cost` on each comparison row |
| 6 | P4.3 Communications — RFQ/negotiation drafts, guardrail, draft→approved→sent, `.eml` | ✅ | `tests/test_communications.py` 8 passed |
| 7 | P4.4 Purchase orders — award, CGST/SGST/IGST, lifecycle, delivery, PDF | ✅ | `tests/test_purchase_orders.py` 6 passed |
| 8 | P5.1–P5.2 Agent runs + LangGraph processing graph | ✅ | `tests/test_processing_graph.py` 2 passed |
| 9 | P5.3 Sourcing graph (stops at awaiting approval) | ✅ | `tests/test_sourcing_graph.py` 3 passed |
| 10 | P5.4 Procurement Assistant (tool loop, org-bound tools, 6-round limit) | ✅ | `tests/test_assistant.py` 5 passed |
| 11 | P6.3 Spend service | ✅ | used by assistant and Analytics API |
| 12 | P6.1 ML reliability from delivered POs + retrain endpoint | ✅ | `reliability.ml` on suppliers; retrain needs ≥ 50 delivered POs |
| 13 | P6.2 Isolation Forest price anomalies (≥ 20 prices) | ✅ | fixed: out-of-range prices now caught (Tukey fence); report regenerated |
| 14 | P6.3 Analytics API — spend, forecast, models | ✅ | `tests/test_analytics.py` 3 passed |
| 15 | P6.4 SCMS real-data demo organization loader | ✅ | 73 suppliers, 10,324 POs, 10,306 prices; login `scms.demo@procurement-demo.com` (password set via `SCMS_DEMO_PASSWORD`) |
| 16 | Frontend — Integrations, Communications, Purchase Orders, Settings, Assistant, Analytics | ✅ | + Award/Negotiate/Run agents on comparison, Draft RFQs, agent timelines, ML badge; all pages browser-checked |
| 16b | Hardcoding review | ✅ | tunables → settings; placeholder JWT secret refused outside dev; `.env` anchored; compose/env examples → OpenRouter; demo creds env-overridable |
| 17 | Final verification — full pytest, E2E script, `tsc` + `vite build`, browser check | ✅ | pytest 144 passed · E2E 147/147 · tsc + build clean · pages checked |
| 18 | Docs — README, ROADMAP status, handoff | ✅ | ROADMAP: 15/15 synopsis features done |
| 19 | Commit on `feature/phases-3-6` | ✅ | local only, not pushed; merge target (`master` vs `main`) awaits the team |
| 20 | Team adds `OPENROUTER_API_KEY` + Google OAuth client, verifies live | ⚠️ | needs the team |
| – | `/graphify` knowledge graph of the repo | ⏸️ | stopped on request; unlabeled graph in `graphify-out/` (git-ignored) |

## Multi-agent upgrade (20 Sep 2026)

| # | Task | Status | Evidence / notes |
|---|---|---|---|
| A1 | Shared agent loop (assistant + specialists on one LangGraph loop) | ✅ | `services/agents/loop.py` |
| A2 | Supervisor agent routes each turn (LLM, bounded by policy) | ✅ | `tests/test_supervisor.py` — illegal model choices fall back to policy |
| A3 | Handoffs between agents (`Command(goto=...)`) | ✅ | supervisor ↔ 5 specialists |
| A4 | Durable pause/resume for approval + step budget | ✅ | state in `agent_runs`; resume after approval creates the PO |
| B1 | Negotiation Agent with retrieval (performance, price history, past negotiations) | ✅ | guardrail tool rejects leaks; agent rewrites |
| B2 | Critic Agent reviews drafts; deterministic guardrail stays the hard gate | ✅ | rejection falls back to template |
| B3 | Risk Agent (ML) consulted before ordering | ✅ | raises a concern → negotiate first |
| C1 | Monitor Agent starts sourcing when quotations arrive | ✅ | `tests/test_monitor_agent.py` |
| C2 | Watchdog drafts follow-ups for overdue deliveries | ✅ | one draft per order, never repeated |
| D1 | Extraction Agent self-corrects using validator feedback | ✅ | re-reads once, keeps the better result |
| E1 | Backend regression | ✅ | **158 passed** |
| E2 | Frontend for supervisor runs (reasoning + resume) | ✅ | timeline shows routing reasons; Continue/Stop resume the run — verified in the browser |
| E3 | Docs, E2E extension, commit and push | ✅ | E2E **155/155**; README agent table; pushed to `main` |

## Synopsis completion + ML strengthening (20 Sep 2026)

| # | Task | Status | Evidence / notes |
|---|---|---|---|
| F1 | ML: probability calibration | ✅ | Brier 0.167 → **0.099**, now better than both baselines |
| F2 | ML: precision/recall reported, plus a screening operating point | ✅ | shipped 0.36/0.55; screening 0.32/0.92 |
| F3 | ML: date-based split so an org can retrain on a short history | ✅ | `train_end_date` |
| G1 | Google Drive upload for purchase orders (last unbuilt stack item) | ✅ | `tests/test_drive.py` 6 tests; "Save to Drive" on the PO page |
| G2 | Delivery **dates** extracted, not just lead days | ✅ | `tests/test_delivery_dates.py` 8 tests; sets the PO's expected date |
| G3 | Verification | ✅ | pytest **172 passed**; E2E **156/156**; tsc + build clean |
| G4 | Placeholders where credentials are missing | ⚠️ | Drive/Gmail → 503 naming the missing setting; AI → template fallback |

## Security + LLM council (21 Sep 2026)

| # | Task | Status | Evidence / notes |
|---|---|---|---|
| S1 | GitHub secret audit | ✅ | no API key ever committed (tracked files + full history scanned) |
| S2 | JWT placeholder guard bypass fixed | ✅ | the `.env.example` placeholder used to pass in production; `tests/test_config_secrets.py` |
| S3 | Published demo password removed and rotated | ✅ | loader generates a random one unless `SCMS_DEMO_PASSWORD` is set |
| C1 | A different model per task (`LLM_TASK_MODELS`) | ✅ | 8 tasks; unlisted tasks use the default model |
| C2 | LLM council: answer → anonymous peer review → monitor decides | ✅ | `CouncilProvider`; failing members dropped; transcript kept |
| C3 | Council wired into real agent runs | ✅ | e.g. council as Critic rejects a draft in a full supervisor run |
| C4 | API key placeholders | ⚠️ | `OPENROUTER_API_KEY`, `LLM_TASK_MODELS`, `COUNCIL_MODELS`, `COUNCIL_MONITOR_MODEL` await your values |
| I1 | Official Indian data: GST HSN master (21,935 codes) | ✅ | `ml/data/india/`; found a data error in the official file (8539) |
| I2 | Indian benchmark: 114 quotation-style items, 29 dev / 85 held-out test | ✅ | labels checked against the master |
| I3 | HSN suggestion: text shortlist + checked model decision | ✅ | `tests/test_ml_hsn.py` 9 tests; `GET /analytics/hsn` |
| I4 | Held-out accuracy | ✅ | text alone **54.1%**; with the model stage **98.8%** (84/85, all 85 answered by the model), dev 93.1% — `python -m ml.hsn dev test --llm` |

## Reporting decision (22 Sep 2026)

| # | Task | Status | Evidence / notes |
|---|---|---|---|
| R1 | USAID dataset is the headline ML result | ✅ | README leads with ROC-AUC 0.83 on 2,545 unseen shipments; HSN marked supplementary until its model stage is measured |


## Direct AI vendors + review prep (23 Sep 2026)

| # | Task | Status | Evidence / notes |
|---|---|---|---|
| V1 | Direct vendors (Gemini, Grok, Qwen, Ollama) usable at once via `vendor:model` | ✅ | `tests/test_vendors.py` 6 tests; Gemini SDK removed (one HTTPX client for all) |
| V2 | Full regression | ✅ | pytest **204 passed** (MongoDB must be running) |
| V3 | Key placeholders in `backend/.env` | ⚠️ | `GROK_API_KEY`, `QWEN_API_KEY` await your values; `GEMINI_API_KEY` has a value, and a live call returned 404 "model not found", to be checked when the keys land |
| V4 | Mid-sem review sheet (stack, full forms, all parameters) | ✅ | published as a private artifact |
| V5 | Live council + HSN-with-LLM measurement | ⬜ | runs as soon as the keys are in |
| V6 | Ollama dropped from the plan (no local install) | ✅ | still supported in code (synopsis option); nothing configured to use it |
| V7 | Training curves (trees, boosting rounds, depth, LR iterations) measured on training years only | ✅ | `python -m ml.training_curves` -> `ml/artifacts/training_curves.json`; boosting peaks at round 827; time-ordered check prefers shallow trees |
| V8 | Review sheet: exact agent behaviour + "vs AI wrapper" + training section | ✅ | same artifact, version 3 |
| V9 | RapidOCR pinned (the OCR engine actually in use) | ✅ | Tesseract not installed on the demo laptop |
| V10 | Presentation screenshots (16, 3200x1800) | ✅ | `presentation-screenshots/` |
| V11 | Review sheet: slide check + ROC-AUC/OCR/RF/IF explanations + PDF | ✅ | `Procurement_Assistant_Review_Sheet.pdf` |
| V12 | HSN with the model stage, measured cleanly (paced to stay inside free-tier limits) | ✅ | 98.8% held-out, 100% chapter; an unpaced run scored 80.0% because 27 items fell back to text matching |
| V13 | Project report (16 sections, VIT format: A4, margins, Times New Roman, logo) | ✅ | `Autonomous_Procurement_Assistant_Project_Report.docx`, schema-validated; kept local, not pushed |
| V14 | Extraction routed to NVIDIA Nemotron 3.5 Bolt to keep Groq's 8k tokens/min free | ✅ | 5/5 sample quotations good at 10.3 s average (Nemotron Ultra 5/5 at ~38 s; Groq Qwen 3/5). Small sample: 5 files |
| V15 | Council on three vendors (Groq Qwen, NVIDIA Nemotron Ultra, Gemini Flash-Lite), Groq monitor | ✅ | live run 17 s, no member dropped |
| V16 | HSN routed to Gemini 3.1 Flash-Lite, the model the 98.8% was measured with | ✅ | a Groq-only run was invalid (78 of 114 calls rate-limited: HSN calls ~1.5k tokens vs Groq's 8k tokens/min) |
| V17 | Speed: one shared connection pool per endpoint (-0.25 s/call) and low reasoning effort on Groq gpt-oss (0.47 -> 0.26 s) | ✅ | 216 tests pass; measured on short calls |
| V18 | Groq daily limit found: gpt-oss-120b allows 200,000 tokens/day per model (used up by testing) | ⚠️ | no automatic fallback to another vendor yet; spread tasks over Groq models and NVIDIA |
| V19 | Rigorous model benchmark (7 models x extraction, HSN, routing, leak test, tool calling) and routing decided from it | ✅ | `ml/artifacts/model_benchmark.md`; council now 2.6-3.2 s; Gemini marked text-only (rejects tool calls); small samples |
| V20 | Automatic vendor fallback (`a|b|c` specs), cooldown for a failed vendor, tool loops skip text-only vendors | ✅ | `tests/test_fallback.py`; live: with Groq's key broken every task and the council still worked via NVIDIA/Gemini |
| U1 | UI/UX overhaul: "Ledger Console" design system (graphite + ignition amber, Bricolage/Geist type), glass cards with cursor spotlight, glow buttons, animated nav, Ctrl+K command palette, page transitions, live supply-network canvas hero on dashboard and login, count-up KPIs, skeleton loaders, dark-first with a matching light theme | ✅ | tsc + vite build clean; every page checked in dark, light on key pages, phone layout on login/dashboard; no new npm packages |
| U2 | Production-ready simplification: calm light-first palette, flat surfaces, plain-language menu and copy, dashboard rebuilt as "what needs me today", all notes/banners/developer wording removed, no glow/animation/3D | ✅ | tsc + build clean; every page screenshot-checked on desktop, key pages on phone |
| U3 | 502 hardening: reads retry on 502/503/504 with backoff; friendly messages instead of raw gateway errors | ✅ | the 502 was the proxy answering while the backend restarted; PO page returned 0 errors in 15 calls through the proxy |
| P1 | Analytics speed: results cached by data fingerprint, only needed fields fetched, ML model warmed at startup, supplier risk cached, batched counts | ✅ | spend/forecast 3.7-5 s -> ~0.1 s repeat; 232 tests pass |
| P2 | Negotiation email no longer says "longer credit period than 0 days" | ✅ | tests/test_communications.py |
| Q1 | Grounding check: every figure the model reports must appear in the document it read | ✅ | `services/procurement/grounding.py`; invented amounts are errors (triggers the self-correction), computed totals are allowed; `tests/test_grounding.py` incl. a fault-injection eval on the 5 sample quotations |
| Q2 | Assistant retrieval: `search_records` over quotations and e-mails (TF-IDF, no new service) | ✅ | `services/agents/retrieval.py`; unrelated questions return nothing; `tests/test_retrieval.py` |
| Q3 | Forecast: moving-average and smoothed-level methods, chosen from three backtest origins | ✅ | honest check on a final 6 months not used for selection: HRDT sMAPE 66.9 -> 53.6; ARV unchanged at 147.4 (lumpy demand). The sMAPE columns in `analytics_evaluation.md` are now averages over three backtest origins, so they are NOT comparable with the earlier single-holdout figures (ARV 137.7) |
| Q4 | ML: boosting at 800 rounds, forest/boosting blend, selection on forward-in-time folds | ❌ tried, not kept | each scored worse on the later test period (blend ROC-AUC 0.816, forward selection picked logistic regression 0.808, shipped forest 0.832); the shipped forest stays; more real data is the way forward |
| Q5 | Vision second reader: scanned files and photos are read from the image and compared with the OCR reading | ✅ | `services/documents/second_reader.py`; `read_image` on the OpenAI-compatible provider and the fallback chain; live on the 2 scanned samples: Gemini read both correctly in 3-4 s, no false disagreement, a tampered price and total caught; `tests/test_second_reader.py` |
| Q6 | Quotation page: the original file beside the numbers, doubtful cells highlighted with the reason | ✅ | `QuotationDetail.tsx` (image or PDF preview fetched with the login token); tsc clean; checked in the browser on a real photo quotation |
| Q7 | Embedding search for RAG (Gemini `gemini-embedding-001`, cached; keyword fallback) and `similar_past_prices` for the assistant and the negotiation agent | ✅ | negotiation sees anonymous ranges plus this supplier's own earlier prices only (no competitor names); live: "plastic tubing" found the PVC pipe quotes; `tests/test_retrieval.py` |
| N1 | Team datasets checked: `hsn_dataset_700.csv` (750 items), `late_delivery_dataset_4000.csv` (4,000 orders), `HSN_Training_Dataset.pdf` | ✅ | copied to `ml/data/india/`; all 750 HSN labels are valid official headings; supplied by the team as real vendor data; source not independently verified |
| N2 | HSN on the broader 750-item set | ✅ | text matching 27.6% top-1; with the model 94.0% on 100 items (the 98.8% was on an easier set); examples shown to the model did not help (92.0%) so are not used; closest labelled item (53%) is the no-model fallback |
| N3 | Late delivery from order features (`ml/sme_orders_eval.py`) | ✅ | later period: ROC-AUC 0.71 against 0.66 for the supplier's late rate alone; ceiling about 0.71 (a shuffled split gives the same); shipped SCMS model unchanged |
| N4 | Price-error detector rebuilt on the labelled price files (`ml/anomaly.py`, `ml/price_errors_eval.py`) | ✅ | decision is now a z-score on log price (2.7 / 5), the Isolation Forest only corroborates; judges from 8 past prices instead of 20. Later 150 quotes, untouched: precision 0.75, recall 1.00 (HIGH only 0.83 / 0.90); before, on all 300: 0.47 / 0.96 with 81 of 224 correct quotes flagged. Real SCMS prices flagged: 1.6% (was 11.1%). labels supplied by the team; source not independently verified |
| R1 | First run on the team's real quotations (23 distinct files: typed PDFs, phone photos, handwritten slips, Excel, ride screenshots) | ✅ | found: `.xls` unreadable (missing `xlrd`), handwriting read badly (`/-` read as a digit: 12,154 became 121,541; a slip read as 0 items), transport counted twice in a total check (false alarm), columns with swapped headings |
| R2 | Fixes from R1 | ✅ | `xlrd` added; image reading adopted when the text reading finds no items; an amount with one extra trailing digit is corrected from the image (both readings kept); freight that is also a line is not added twice; prompt rule for swapped quantity/rate columns |
| R3 | Accuracy on 7 real documents with answers read off the originals (203 fields: quantity, rate, line total, grand total) | ✅ | text reading 191/203 (94.1%) -> after the second reader 196/203 (96.6%). Handwritten slips remain weak (Tanpure quote 2 of 6 fields). One quotation (SP Stationers) has Our Rate / Qty headings swapped and a row with no units: still read the wrong way round on that row. Small sample, answers read by me, not an independent label set |
| V21 | Rigorous validation of every headline number (`docs/VALIDATION_REPORT.md`; `ml/validate_numbers.py`, `scripts/measure_latency.py`) | ✅ | intervals, difficult cases, latency; HSN revised to 91% broad / 98.8% easy; forecast withdrawn as weak (about 55% error); risk model weak within shipment types (RDC 0.56) |
| V22 | 7,900 generated stress tests (`tests/test_stress_*.py`) | ✅ | 8,117 pass, 60 skipped; found a forecast crash on short series, fixed |
| V23 | Fixes from validation | ✅ | GSTIN check digit; incomplete lines need review; PDFs with page images also read as images; OCR 38 s to 16 s per photo; forecast keeps the linear trend unless beaten by 25% |
| F1 | Forecast rebuilt: Croston default, error as total miss over total demand, a likely range, a "how sure" label, current month left out; screen shows range and label | ✅ | on 4 real SCMS series at 12 cut-offs: error 30 / 55 / 31 / 21% against 38 / 58 / 35 / 26% for the linear trend; range holds 75 to 78% of actual months; earlier forecast figures were scored against months SCMS never recorded and are withdrawn; `tests/test_ml_forecast.py` + 300 seasonal/lumpy stress cases (found and fixed a second short-series crash) |
| D1 | README rewritten to the standard layout (about, stack, getting started, usage, structure, roadmap, contributing, license); the previous README is `docs/TECHNICAL_REFERENCE.md`; screenshots in `docs/images/` | ✅ | no open-source license chosen yet |

## Extraction benchmark and hardening (27 Nov 2026)
| # | Task | Status | Evidence / notes |
|---|---|---|---|
| E1 | 130-quotation benchmark (`quotation_dataset.zip`, code-generated, full answer key) wired into `ml/extraction_benchmark.py`; split by request: 90 tune / 40 locked | ✅ | `docs/EXTRACTION_BENCHMARK.md`; locked split read once, never used for choices |
| E2 | Photos and scans read from the page image; clearer field definitions; dates like "25-Oct-26"; delivery phrases; empty image reading retried once | ✅ | tune 84.9% -> 98.2% of fields; **locked 97.7%** (digital 99.8, Excel 100, photo 98.9, scanned 89.6); `tests/test_benchmark_fixes.py` |
| E3 | Arithmetic tolerance 2% -> ₹2 / 0.01%; a total that does not add up needs review; GST-included totals accepted | ✅ | supplier arithmetic mistakes sent for review 0/11 -> 11/11; correct quotations flagged 20/119 (17 carry a discount, not extracted) |
| H1 | Uploads: oversized body refused before parsing (413); file read at most one byte past the limit | ✅ | `tests/test_upload_limits.py` |
| H2 | Originals in MongoDB GridFS (`STORAGE_BACKEND=gridfs`, set in `render.yaml`) | ✅ | `tests/test_gridfs_storage.py`; other organization gets 404 |
| H3 | Cap on concurrent model calls (`AI_MAX_CONCURRENT_CALLS`, default 4) | ✅ | `tests/test_ai_concurrency.py`; free-tier exhaustion had dropped extraction 98% -> 93% |
| H4 | Approving a paused agent run needs admin or procurement manager | ✅ | was open to any member; `tests/test_injection_boundaries.py` |
| H5 | Prompt-injection boundaries tested (no side-effect tools, unknown tools refused, scope-widening arguments dropped) | ✅ | same file, 10 tests |
| H6 | Test runs never reach real AI APIs (vendor keys blanked); a test that relied on a real key fixed | ✅ | full suite 8,461 passed, 60 skipped, 5 min (was 23 min with live calls) |
| H7 | `docs/RELEASE_READINESS.md`: done, deferred with reasons, known limits | ✅ | label: demo-ready, not production-ready |
| H8 | Deferred: boosting/Optuna sweep, per-field provenance, per-user AI limits, monitoring | ⏸️ | reasons in `docs/RELEASE_READINESS.md` |
| H9 | Gmail and Drive with a real mailbox | ✅ partly | team signed in (Google OAuth connected 19 Nov); **Drive verified**: PO-2026-0001.pdf filed to the team's Drive; **Gmail**: connection and sync run without errors, but the last sync scanned 0 messages, so importing a quotation from an e-mail is still to be shown (send one quotation with an attachment to the connected inbox and sync) |
| H11 | `.gitignore` rule `storage/` was hiding `backend/app/services/storage/` (the storage code was never on GitHub; a fresh clone could not start); anchored to `/storage/` | ✅ | `git check-ignore` now clean; package shows as new files |
| H10 | Commit and push | ✅ | approved by the user; Word files, root PDFs, CSVs and the zip left out |

## Gap closure (28 Nov 2026)
| # | Task | Status | Evidence / notes |
|---|---|---|---|
| G1 | Discounts: line and quotation discounts extracted, reconciled, used in comparison and purchase orders (before GST) | ✅ | `tests/test_discounts.py` 7; tune re-read (backup models, Gemini quota spent): discounts 11/13 read, discounted quotes flagged 13/13 -> 4/13; accuracy with Gemini still to re-measure |
| G1b | Readings from a backup AI model always sent for review | ✅ | found on the same run: backup models 89.0% vs 98.2%, silently; `tests/test_benchmark_fixes.py` |
| G2 | Gmail end to end with a real e-mailed quotation | ⏳ | waiting for the team to send one |
| G3 | Sign-in and AI request limits | ✅ | `tests/test_rate_limits.py` 4 |
| G4 | Backup and restore incl. GridFS (`scripts/backup_db.py`) | ✅ | dev database restore identical by hash (13 collections, 21,359 documents); `tests/test_backup_restore.py` |
| G5 | Scanned-PDF improvement | ⏸️ | skipped: no unused labelled scans to measure on |
| G6 | Upload content checks (scripts, launch actions, payload attachments, macros, zip bombs) | ✅ | `tests/test_upload_safety.py` 15; all 38 real quotations pass |
| G7 | Regression: backend, TypeScript, production build | ✅ | backend 8,490 passed, 60 skipped, 0 failed; tsc clean; vite build ok |
| G8 | README: real (16) and code-generated (40 held back) extraction numbers separated | ✅ | README headline table |
| G9 | AI planning commentary removed from public docs | ✅ | readiness, validation report, checklist |
| G10 | Readiness doc: results, untrusted-file handling, assessment | ✅ | demo-ready; pilot-ready after the Gmail import and a Gemini re-read; not production-ready |

## Supplier scorecard (28 Nov 2026)

| # | Task | Status | Evidence / notes |
|---|---|---|---|
| S1 | Old reliability score replaced: profile completeness and our own extraction results no longer count against a supplier | ✅ | `app/services/procurement/reliability.py`; all 145 development suppliers rescored at startup |
| S2 | Scorecard: on-time in full 30, quality 30, fulfilment 15, commercial 15, responsiveness 10 | ✅ | `tests/test_supplier_scorecard.py` 10 (hand-worked cases) |
| S3 | Receipt at delivery: received and rejected per line, invoice amount; editable afterwards | ✅ | Purchase orders page; `PUT /purchase-orders/{id}/receipt` |
| S4 | Cancellation records who cancelled; only the supplier's count | ✅ | cancel asks "Supplier could not deliver" / "We cancelled" |
| S5 | New supplier (fewer than 3 completed orders): no score, neutral 0.5 in ranking, "New supplier" badge | ✅ | comparison and supplier list |
| S6 | Reasons shown with every score | ✅ | supplier list; comparison badge tooltip |
| S8 | Regression: backend 8,500 passed, 60 skipped, 0 failed; tsc clean; vite build ok | ✅ | 28 Nov |
| S7 | Real-world check of the scorecard | ⏳ | needs delivered orders from a pilot; no public dataset has delivery and inspection records |

## Scoring audit fixes (28 Nov 2026)

| # | Finding | Status | Evidence / notes |
|---|---|---|---|
| A1 | OTIF counted orders without receipts as in full | ✅ fixed | only receipted orders decide OTIF; without receipts on-time is used and marked partial |
| A2 | Quality averaged per-line rejection rates | ✅ fixed | total rejected / total received; unequal-line test |
| A3 | In-full ignored rejected quantity | ✅ fixed | accepted = received − rejected, stored per line and used everywhere |
| A4 | Thin evidence produced firm ratings; cancellations called completed orders | ✅ fixed | coverage, confidence, `provisional`; "3 orders assessed: 0 delivered, 3 cancelled by the supplier" |
| A5 | Displayed weights did not reproduce the score | ✅ fixed | `applied_weight` and `contribution` per factor; contributions sum to the score; shown on Suppliers |
| A6 | Response time taken from processing time; repeat sends double-counted | ✅ fixed | email Date header; first send per request; uploads not timed |
| A7 | Invoices not classified | ✅ fixed | correct / overbilled / underbilled; partial, credit note, short delivery not scored; approved revised total |
| A8 | Receipt lines matched by position, quantities loosely checked | ✅ fixed | line index required once each; negative/NaN/Infinity rejected (422), rejected > received (409) |
| A9 | Different currencies priced on one scale | ✅ fixed | other-currency quotations not priced, need review, not recommended |
| A10 | A GST rate was taken to mean the total included GST | ✅ fixed | inclusive / exclusive / unknown from reconciling figures; GST added to exclusive totals |
| A11 | Extraction findings lowered the supplier's score | ✅ fixed | not scored; confirmed supplier errors shown separately after human review |
| A12 | High price anomaly could be the recommendation | ✅ fixed | `requires_review`; recommendation skips it; award needs confirmation, recorded in PO history |
| A13 | Unknown or invalid weight overrides accepted | ✅ fixed | 422 for unknown keys, negative, non-numeric, all zero |
| A14 | Tests | ✅ | `tests/test_supplier_scorecard.py` 27 (every expected number derived in the test); backend 8,517 passed, 60 skipped, 0 failed; tsc clean; vite build ok |

| E1 | Award with no comparison, a quotation not in it, or a stale one | ✅ fixed | 409 in each case; comparison stores an input fingerprint; `test_edge_case_audit.py` (4 tests) |
| E2 | Duplicate POs per request; no atomic/idempotent award | ✅ fixed | one live PO per request via unique `award_key` index; same award repeated returns it (200); 8 parallel awards → 1 PO; agent path guarded |
| E3 | OTIF not partial with some receipts missing; coverage overstated | ✅ fixed | per-factor `evidence`; coverage = Σ weight × evidence; missing receipts neither success nor failure |
| E4 | Defaulted rejected 0 counted as an inspection | ✅ fixed | `rejected_quantity` optional, `inspected` flag per line; legacy 0 not evidence; PO page "Rejected" starts blank |
| E5 | Any correction confirmed unrelated arithmetic errors | ✅ fixed | explicit `POST /quotations/{id}/issue-confirmations` per field; later correction withdraws; button on review screen |
| E6 | All GST bases unknown → raw totals ranked | ✅ fixed | price neutral, not ranked, every row needs review, no recommendation |
| E7 | Delivery written before receipt validated; concurrent actions | ✅ fixed | receipt validated first, saved in one update; compare-and-set on status; 4 parallel delivers → 1 applied |
| E8 | Tests | ✅ | edge-case file 18 failed / 6 passed before, 24 passed after; related suites 130 passed; full backend suite not run this round (stopped on request; covered by F5); tsc clean; vite build ok. Report: `docs/SCORING_FIX_VERIFICATION.md` |
| F1 | Unknown GST basis beside known ones could be recommended/awarded | ✅ fixed | now needs review; award needs confirmation; 3-quotation test |
| F2 | Inspection per order; kg, litres and pieces summed | ✅ fixed | line-level evidence; value-weighted (or quantity / line-average) rejection rate with `method` |
| F3 | Fingerprint ignored scorecards, weights, scoring version | ✅ fixed | `COMPARISON_VERSION`, default weights and supplier scorecards in the fingerprint |
| F4 | One untimed upload cleared silence for every round | ✅ fixed | upload closes only the round open at its upload time |
| F5 | Release check | ✅ | new file 12 failed / 1 passed before, 13 passed after; related 143 passed; **complete backend suite alone: 8,574 passed, 60 skipped, 0 failed**; tsc clean; vite build ok; Gmail end to end still ⚠️ waiting on team |
| F6 | README brought up to date | ✅ | features (GST/currency review gates, evidence scorecard, safe award, receipts), test count 8,574, usage (inspection, confirming supplier errors), roadmap (limits done; spend cap, browser check, scorecard validation, Gmail open) |
| T1 | Review flag too strict | ✅ fixed | computable line amount / subtotal / total no longer flagged; 80% → 61% on 74 dev quotations (8 distinct files: 75% → 62%); no-figure rows kept (real misreads); `test_review_flag.py` 2 failed → 7 passed |
| T2 | Browser tests | ✅ | Playwright, 6 passed against own backend and `procurement_assistant_e2e`; found and fixed the comparison page hiding refused-award reasons |
| T3 | OCR clean-up for photos and scans | ✅ | figure recall tune 78.9% → 80.1% (photos 72.8 → 75.4), locked 82.5% → 84.4% (photos 65.1 → 69.0); handwriting not measured; Tesseract not installed |
| T4 | Regression | ✅ | complete backend suite alone 8,587 passed, 60 skipped, 0 failed; tsc clean; vite build ok |
| C1 | Council: can the ML numbers be improved with the two master prompts? | ✅ | 5 advisors + 3 peer reviews; verdict: partly — trimmed Prompt 1 only (temporal CV, HSN hybrid, scan preprocessing); synthetic data not for headline metrics; `council-report-2026-12-04.html`, `council-transcript-2026-12-04.md` |
| C2 | ML betterment plan | ✅ | `docs/ML_IMPROVEMENT_PLAN.md`: 10 phases (core 0–4 ≈1 week, extended 5–9), gates, team split; found INR-vs-USD feature mismatch in `app/services/analytics/reliability_ml.py:51` (fix = Phase 2) |
| M0 | Phase 0: freeze baseline | ✅ | tag `baseline-2026-12-04`, artifacts copied, hashes; all numbers reproduced except shipment WAPE 21.4 (not 21.0) and extraction 98.0 (not 98.1); `docs/ML_BASELINE.md` |
| M1 | Phase 1: time-ordered CV | ✅ | shipped RF scores ROC-AUC 0.44 / 0.59 / 0.69 on 2010–13 blocks vs shuffled 0.883; temporal selection (LR, 0.808) rejected; check printed in the evaluation report |
| M2 | Phase 2: INR vs USD fix | ✅ fixed | orders converted to the model currency; same order in INR/USD → same risk (test) |
| M3 | Phase 3: segment alert budgets | ✅ | external recall 0 → 18/38 (P 14.6%); overall P 35.8 → 32.0%, R 55.3 → 61.5%; AUC/Brier unchanged |
| M4 | Phase 4: HSN BM25 shortlist | ✅ improved | top-1 54.1 → 67.1% (85 test), 27.6 → 40.8% (750; CI +10.4 to +16.3); Recall@30 79.6 → 83.3%; model stage not rerun |
| M5 | Phase 5: OCR denoise / adaptive threshold | ❌ rejected | all lower figure recall on tune (70.2% current vs 69.8 / 62.0 / 55.1); locked not opened |
| M6 | Phase 6: extra history features (candidate F) | ❌ rejected | PR-AUC 0.391 but ECE 0.083 vs 0.024; documented, not shipped |
| M7 | Phase 7: TSB / tuned Croston | ❌ no gain | app WAPE unchanged 29.8 / 54.8 / 30.7 / 21.4% |
| M8 | Phase 8: synthetic data audit | ✅ | no own-outcome leakage; root CSVs are copies of committed data; augmentation not run (no shared suppliers/dates) |
| M9 | Phase 9: real Indian data | ⚠️ waiting on team | 30–50 real quotations, 20+ handwritten, real SME POs with delivery dates |
| M10 | Ledger, addendum, regression | ✅ | `backend/ml/experiments/LEDGER.md`, `docs/ML_ADDENDUM_2026-12.md`; full backend suite 8,602 passed, 60 skipped, 0 failed |
| M11 | Do the team's synthetic datasets improve the scores? | ❌ no | risk ROC-AUC 0.830 → 0.819–0.830 (no CI above 0); HSN on unseen items 42.6% → 42.6%; 750-set 40.8 → 57.7% is leakage (generator copied 434 items); price mixes within noise; forecasting/OCR unaffected; addendum §7 |
| M12 | Would a model trained from scratch on synthetic data only work on real data? | ❌ no | real 2014–15 test: RF 0.830 → 0.769–0.788 (all CIs below 0); LR 0.808 → 0.351–0.505 (worse than chance); `ml/experiments/synthetic_only.py`, ledger row 17 |
| M13 | Vision reader: Gemini 3.1 Flash-Lite (current) vs Gemini 3.5 Flash on 6 photographed real quotations (2 handwritten), 2 runs each | ⚠️ inconclusive | free tier failed most calls (Flash-Lite answered 1/12 "unavailable", 3.5 Flash 7/12 "rate limit"); every reading that came back was 100% right, incl. both handwritten slips (3.5 Flash 9/9 fields); answers read by Claude, scratchpad only, nothing changed in the app |
| M14 | Retry rate-limited / unavailable AI calls | ✅ | up to 2 retries; wait read from the error text when no Retry-After header; daily quotas fail at once so the next vendor answers; pause held outside the call cap; 7 new tests; full suite 8,609 passed, 60 skipped, 0 failed |
| M15 | Recalibrate candidate F (v3 RF) with the champion recipe | ❌ rejected | val PR-AUC 0.499 → 0.525, test PR-AUC 0.331 → 0.387, ROC 0.833; ECE 0.0309 > limit 0.0284; external vendors caught 47% → 5%; ledger row 18 |
| M16 | HSN with the model on the 750-item set (BM25 shortlist) | ✅ re-measured | 150 random items: top-1 91.3% (CI 85.7–94.9), all model-answered; text-only 44.0%; ledger row 20 |
| M17 | Synthetic handwriting stress test (team zip, 20 AI-generated slips) | ✅ stress test only | 97.9% of fields, grand total 20/20, both arithmetic errors flagged, 2 invented values; not a real-handwriting claim; scratchpad only |
| M18 | Real handwritten notebook bills (10 photos, IMG_4439–4448), answer key typed by Claude, needs a team check | ✅ first real number | 93.0% of fields as scored; 97.3% without delivery (app does not turn a delivery *date* into days: 0/10); grand total 9/10, lines 98.3%, nothing invented, both wrong totals flagged; misses: 45,000 instead of the written 65,000, discount read as freight, "Fortiture", 6 chairs for 10, bill 25606 for 25106, 1,000 for 1,600; scratchpad only |
| M19 | Real handwritten quotations (8 photos, Written.zip: Koyna, Bhima, Pond, Mat, Mula, Faab, ABC Tent House, Deccan), answer key typed by Claude, needs a team check | ✅ measured | 83.1% of fields as scored; 87.5% without delivery (date not turned into days: 0/8); pages 2–8 without delivery 94.7%; lines 97.2%, nothing invented, both wrong totals flagged; page 1 failed (OCR got 278 characters, image reader gave no answer: no totals or date); other misses: GSTIN 3/8 (Z read as 2 or 7, O vs 0), freight 80 for 180, "ER-041" for MER-041, 30% for 50% advance; scratchpad only |
| M20 | Final stress check (12 Dec) | ✅ all green after 1 fix | backend 8,610 passed / 60 skipped / 0 failed; browser tests 6/6; frontend type check + build pass (lint 0 errors, 8 warnings); live API: login, 16 endpoints, bad login and no token refused; live upload of 2 PDFs (totals exact) + 1 handwritten photo; live supervisor agent ran with (llm) routing and paused for approval; **fixed**: a quotation quoting none of the requested items was recommended on price (award already refused it); now needs review, new test; README handwriting and test count updated |
| M21 | Send on WhatsApp (personal WhatsApp, click-to-chat) | ✅ | `GET /communications/{id}/whatsapp` returns a wa.me link with the supplier's mobile number and the approved text; refused before approval (409) and without a valid mobile number (422); Indian numbers normalised (+91, 0 prefix, bare 10 digits; landlines refused); button on the Emails screen, opens in a new tab (same tab if pop-ups are blocked); 13 new tests; checked live: WhatsApp showed "Chat on WhatsApp with +91 98220 41556" with the full RFQ |
| M22 | Fix 3 audit findings (external audit report) | ✅ | (1) supervisor looped re-ordering when there was nothing to negotiate: now orders once and waits for the PO approval, and Continue approves the right step; (2) a misread supplier email/oversized field from extraction is dropped before saving, so the supplier list cannot fail to load; (3) PO detail now resets when switching orders (quantities from one order could be submitted on another); 3 new tests; supervisor/document/supplier tests 58 passed, browser tests 6/6, frontend type check + build OK; full suite before these fixes 8,623 passed |
