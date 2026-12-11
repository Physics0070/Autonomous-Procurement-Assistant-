# Autonomous Procurement Assistant

An AI-assisted procurement platform for small and medium businesses in India: it reads supplier quotations from any source, ranks the suppliers with transparent rules, and drafts the negotiation and the purchase order for a person to approve.

![Home screen](docs/images/home.jpg)

## Table of Contents
- [About the Project](#about-the-project)
- [Tech Stack](#tech-stack)
- [Getting Started](#getting-started)
- [Usage](#usage)
- [Project Structure](#project-structure)
- [Roadmap](#roadmap)
- [Contributing](#contributing)
- [License](#license)

## About the Project
Small businesses collect quotations as PDFs, phone photos, spreadsheets and e-mails, retype the figures, compare them by hand and write purchase orders with the GST split themselves. It is slow, and one mistyped quantity or missed tax rate costs real money. Enterprise procurement suites solve this but are costly and need ERP integration.

This project automates that chain while keeping a person in charge:

- **Collect:** upload PDF, scan, photo, Excel (`.xlsx` and old `.xls`) or CSV, or collect automatically from Gmail (read-only).
- **Understand:** OCR where needed, AI extraction, then checks that every figure appears in the document, the arithmetic adds up, the GST number's check digit is valid, and a second reader looks at the page image and flags any amount the two readings disagree on.
- **Compare:** weighted scoring in code (price, delivery, payment terms, supplier performance, other terms) with a written explanation. The language model never does arithmetic. Prices are compared only when their GST treatment is known and in the same currency; a quotation in another currency, with an unknown GST basis, a price far out of range or none of the requested items needs review and is never the recommendation.
- **Score suppliers on evidence:** a rule-based scorecard from your own records (on-time in full from recorded receipts, rejection rate from lines actually inspected, fulfilment, invoice checks, reply time per quote request). Each factor shows how much of it is backed by records; with too few orders a supplier is "new" or "provisional" rather than guessed.
- **Act:** RFQ and negotiation e-mail drafts with a guardrail that stops them naming a competitor, and purchase orders with the correct CGST, SGST or IGST split and discounts, a PDF, and filing to Google Drive. An award needs an up-to-date comparison, and a request has at most one live purchase order. What arrived, what was rejected at inspection and what was invoiced are recorded on delivery.
- **WhatsApp (personal):** an approved RFQ, negotiation or purchase-order message can be sent from the buyer's own WhatsApp: **Send on WhatsApp** opens WhatsApp's official click-to-chat link (`wa.me`) with the supplier's mobile number and the approved text already filled in, and the person presses send. Normal WhatsApp has no API, so the server never sends anything itself; unofficial WhatsApp Web bots were rejected because they break WhatsApp's terms and risk the user's number.
- **Negotiate:** the asked-for price comes from one of two places. The Negotiate button asks for 5% below the quotation's pre-GST subtotal by default (`NEGOTIATION_DEFAULT_DISCOUNT_PCT`), or the discount or exact price the buyer types; the AI only rewrites the wording and must keep every figure. In a supervisor run, the Negotiation Agent first looks up what was paid and quoted before for these items, this supplier's delivery record and earlier negotiations, then proposes its own target; a guardrail rejects any draft that names another supplier or their amount, a critic model rejects invented figures, and if either fails the 5% template is used. Every negotiation e-mail waits for a person's approval.
- **Decide:** a supervisor agent routes specialist agents (comparison, recommendation, risk, negotiation, purchase order), pauses for approval, and resumes. An assistant answers questions from your own records.
- **Learn:** calibrated late-delivery risk, price-error detection, spend reports, demand forecasts with a range, and HSN code suggestion from the official GST master.

Nothing is e-mailed by the app and nothing is ordered without a person approving it. Missing data stays missing instead of being guessed.

![A quotation next to its original, with doubtful cells highlighted](docs/images/quotation-review.jpg)

**Headline numbers** (re-measured with confidence intervals in [docs/VALIDATION_REPORT.md](docs/VALIDATION_REPORT.md); the December 2026 ML re-check, with every experiment tried and rejected, is in [docs/ML_ADDENDUM_2026-12.md](docs/ML_ADDENDUM_2026-12.md) and [backend/ml/experiments/LEDGER.md](backend/ml/experiments/LEDGER.md); what is and is not ready is in [docs/RELEASE_READINESS.md](docs/RELEASE_READINESS.md)):

| Measure | Result |
|---|---|
| Late-delivery risk, ROC-AUC on 2,545 later USAID shipments | 0.832 [0.815 to 0.850], against 0.761 for the supplier's own record. Trained on earlier years and tested on the next one, it is weaker (0.44 to 0.69), so it is a warning signal, not a decision |
| Late-delivery alerts (per-segment thresholds, Dec 2026) | 61.5% of late orders caught, 32.0% of alerts right; external vendors 18 of 38 caught (0 before) |
| Extraction on **real supplier quotations** (16 documents; answers read off the originals during development, not an independent label set) | 96.6 to 96.9% of fields (typed documents about 98%). Real handwriting, 11 Dec (answer keys typed by the team, not independent): 93.0% on 10 notebook bills and 83.1% on 8 handwritten quotations; line items 97 to 98%, no values invented, every wrong total flagged; known gaps: GSTINs and delivery written as a date |
| Extraction on **code-generated benchmark quotations** (40 held back and read once, not real suppliers' documents) | 97.7% of fields (digital PDF 99.8%, Excel 100%, photo 98.9%, scanned PDF 89.6%); current benchmark, all 130 re-scored on 4 Dec: 98.0% (scanned PDF 96.8%, photo 95.0%); method in [docs/EXTRACTION_BENCHMARK.md](docs/EXTRACTION_BENCHMARK.md) |
| OCR alone on photos (before the AI reads the text) | finds about 70 to 75% of the printed figures; the AI extraction and the image second reader take field accuracy to about 97% on real typed quotations |
| Supplier arithmetic mistakes sent for review | 11 of 11 on the code-generated benchmark; 4 of 4 on the real handwritten documents |
| HSN code, heading accuracy with the model | 91.3% [85.7 to 94.9] on 150 random items of the team's 750-item set (11 Dec), 98.8% on the easy benchmark; without the model (BM25 text search) 67.1% on the benchmark test items and 40.8% on the 750 |
| Demand forecast error (WAPE, 4 real SCMS series, 12 cut-offs) | 21.4% shipment count, 29.8% ARV, 30.7% order value, 54.8% HRDT (bursty demand) |
| Price errors caught (team-supplied labelled file) | precision 0.75, recall 1.00 |
| Automated tests | 8,623 passing, 60 skipped, 0 failing in the latest complete run (12 Dec 2026; 3 tests added since for the audit fixes, also passing) (about 420 written test functions, expanded to 8,000+ generated stress cases), plus 6 of 6 browser tests of the main flow; a final end-to-end check on 12 Dec also ran live uploads and the live AI agent; fix-by-fix results in [docs/SCORING_FIX_VERIFICATION.md](docs/SCORING_FIX_VERIFICATION.md) |

**Team:** Vishwajeet Surve, Soham Joshi, Soham Mote and Atharva Sonje, Department of Computer Engineering, Vishwakarma Institute of Technology, Pune. Guide: Prashant L. Mandale.

## Tech Stack
- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS, Radix UI, TanStack Query, Recharts
- **Backend:** Python 3.12, FastAPI, LangGraph (agents)
- **Database:** MongoDB 7 (Motor), every record scoped to an organization
- **AI:** Gemini, Groq and NVIDIA models behind one provider layer with automatic fallback (`vendor:model|vendor:model`); Gemini also reads page images and creates embeddings
- **Machine learning:** scikit-learn (random forest, isolation forest, Croston forecasting), TF-IDF and embedding search
- **OCR and documents:** Tesseract or RapidOCR, PyMuPDF, openpyxl, xlrd
- **Integrations:** Gmail API (read-only), Google Drive API, Google OAuth 2.0
- **Infrastructure:** Docker, Docker Compose, a one-service Render blueprint

## Getting Started

### Prerequisites
- Python 3.12 or newer
- Node.js 20 or newer
- MongoDB 7 listening on `127.0.0.1:27017` (or Docker, which brings its own)
- Optional: Tesseract OCR (faster scanned-photo reading; RapidOCR is used when it is missing)
- Optional: API keys for Gemini, Groq or NVIDIA, and a Google OAuth client for Gmail and Drive. Without keys the app still runs, using a rule-based reader and template drafts.

### Installation

1. Clone the repository:
   ```bash
   git clone https://github.com/Physics0070/Autonomous-Procurement-Assistant-.git
   cd Autonomous-Procurement-Assistant-
   ```
2. Install the backend dependencies:
   ```bash
   cd backend
   python -m venv .venv
   source .venv/bin/activate        # Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```
3. Configure environment variables:
   ```bash
   cp .env.example .env
   # Set JWT_SECRET_KEY (python -c "import secrets; print(secrets.token_urlsafe(48))")
   # Add GEMINI_API_KEY / GROQ_API_KEY / NVIDIA_API_KEY and the Google OAuth values if you have them
   ```
4. Start the backend (from `backend/`):
   ```bash
   uvicorn app.main:app --port 8000
   ```
5. In a second terminal, start the frontend:
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
6. Open <http://localhost:5173>, choose **Create one** on the sign-in page, and register a workspace.

**Or with Docker** (includes MongoDB and Tesseract):
```bash
cp .env.example .env     # set JWT_SECRET_KEY and any API keys
docker compose up --build
```
The web app is on <http://localhost:5173> and the API documentation on <http://localhost:8000/docs>.

Every setting, with its default and what happens without it, is listed in the [technical reference](docs/TECHNICAL_REFERENCE.md#environment-variables).

## Usage

In the app: **Upload quotation**, check anything marked "Needs checking" next to the original file (an arithmetic mistake that really is on the document can be confirmed as the supplier's own error), **Compare prices**, then **Negotiate** or **Award**. Drafts wait on the Emails and Purchase orders pages until you approve them. When goods arrive, mark the order delivered and record what was received; leave "Rejected" blank until the goods are inspected. These records are what the supplier scorecard is built from.

Through the API (interactive documentation at `/docs`):

```bash
# sign in
curl -s -X POST http://127.0.0.1:8000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email": "you@company.com", "password": "your-password"}'

# upload a quotation with the returned token
curl -s -X POST http://127.0.0.1:8000/api/v1/documents/upload \
  -H "Authorization: Bearer <token>" \
  -F "file=@backend/samples/quotation_new_bharat.pdf"
```

Checks and measurements (from `backend/`, MongoDB running):

```bash
pytest -q                                  # 8,000+ unit, API and stress tests, about 6 minutes
cd ../frontend && npm run test:e2e          # browser tests of the main flow (own servers and database; see frontend/e2e/README.md)
python -m ml.validate_numbers              # risk, price-error and forecast numbers with intervals
python scripts/measure_latency.py --ai     # API latency (needs DEMO_EMAIL and DEMO_PASSWORD set)
python scripts/make_samples.py             # regenerate the sample quotations
python -m ml.hsn dev test --llm            # HSN accuracy with the model (paced for free-tier limits)
```

The complete picture (all numbers, models, APIs and limits) is in the [final report](docs/FINAL_REPORT.md); more detail on the pipeline and design decisions is in the [technical reference](docs/TECHNICAL_REFERENCE.md).

## Project Structure
```text
├── backend/
│   ├── app/
│   │   ├── api/            # FastAPI routes
│   │   ├── services/       # documents, procurement, agents, automation, analytics, channels
│   │   ├── integrations/   # AI vendors, Gmail, Google Drive, storage
│   │   ├── repositories/   # MongoDB access, always scoped to an organization
│   │   └── workers/        # processing queue, Gmail scheduler, agent watchdog
│   ├── ml/                 # late-delivery risk, price errors, forecast, HSN, evaluation scripts
│   │   ├── data/           # SCMS loader and the team's labelled HSN, price and order files
│   │   └── artifacts/      # trained model and every evaluation report
│   ├── scripts/            # sample generators, demo seeding, latency measurement
│   └── tests/              # unit, API and generated stress tests
├── frontend/src/           # React app: pages, components, hooks
├── docs/                   # technical reference, validation report, roadmap, screenshots
├── Dockerfile              # one image serving the API and the web app
├── docker-compose.yml      # MongoDB, backend and frontend
├── render.yaml             # one-service deployment blueprint
└── README.md
```

## Roadmap
- [x] Quotation ingestion from upload and Gmail, with OCR and extraction
- [x] Validation, grounding check and image second reader
- [x] Deterministic supplier comparison and ranking with explanation
- [x] RFQ and negotiation drafts, purchase orders with GST, PDF and Drive filing
- [x] Supervisor and specialist agents with approval pause and resume
- [x] Late-delivery risk, price-error detection, forecast with range, HSN suggestion
- [x] Assistant with search over your own quotations and e-mails
- [x] Dark amber interface and the original file beside the extracted numbers
- [x] 8,000+ automated tests and a published validation report (latest complete run: 8,623 passed, 60 skipped)
- [x] Browser tests of the main flow (Playwright)
- [x] Fewer needless review flags: figures that can be computed exactly are shown as computed, not flagged
- [x] Evidence-based supplier scorecard: receipt-based on-time in full, line-level inspection, invoice checks
- [x] Safe award: fresh comparison required, one live purchase order per request, GST basis reviewed
- [x] Image clean-up before OCR (photos: 72.8% to 75.4% of printed figures found on the tune split, 65.1% to 69.0% on the locked split)
- [ ] Install Tesseract and compare it with RapidOCR on the same benchmark
- [x] Real handwriting measured on 18 documents (93.0% on 10 bills, 83.1% on 8 quotations; answer keys typed by the team)
- [x] Final end-to-end check (12 Dec): all tests, browser tests and a live run; one fix (a quotation for none of the requested items is never recommended)
- [ ] Reliable handwriting: make the page-image reading the main one for low-confidence scans, and fix handwritten GSTINs and delivery written as a date
- [x] Sign-in and AI request limits, upload content checks, backup and restore script
- [ ] An AI spend cap, shared rate-limit store for more than one server, then a public deployment
- [ ] Negotiation: keep the agent's target within 0 to 20% below the quote, and say "before GST" in the template's asked-for amount
- [x] Send approved messages from personal WhatsApp (click-to-chat link, supplier's mobile number, approval required)
- [ ] Receive quotations from personal WhatsApp through the phone's share menu (installable app with a share target)
- [ ] WhatsApp Business collection
- [ ] Check every page on a phone and in every state (the main flow is now covered by browser tests on desktop)
- [ ] Validate the scorecard thresholds against real pilot deliveries
- [ ] Verify Gmail end to end with a real mailbox (not yet done: needs one quotation sent as an attachment from
      another address to the connected inbox; Drive filing is verified)

## Contributing
Contributions are welcome.

1. Fork the repository and create a branch: `git checkout -b feature/short-description`.
2. Make your change, and add a test for it. Logic that handles money, tax or extraction needs one.
3. Run `pytest -q` from `backend/` and `npx tsc --noEmit -p .` from `frontend/`; both must pass.
4. Commit with a message that says what changed and why, then open a Pull Request.

Never commit `.env`, API keys or customer documents.

## License
No open-source license has been chosen yet. Until one is added, all rights are reserved by the authors. Datasets: the late-delivery model uses the USAID Supply Chain Management System delivery history, published by USAID, and the HSN master comes from the GST portal.
