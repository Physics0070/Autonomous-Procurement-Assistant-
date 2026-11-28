# Browser tests

The main buyer flow in a real browser: sign in, compare two quotations, award one, see a second award on the same
request refused with the server's reason, approve, send and deliver the order with one line left uninspected, and
confirm a supplier's arithmetic error on a quotation.

```bash
cd frontend
npm run test:e2e
```

* **Needs:** MongoDB on `127.0.0.1:27018` (or whatever `MONGODB_URI` in `backend/.env` says), the backend virtual
  environment in `backend/.venv`, and Microsoft Edge (set `E2E_BROWSER_CHANNEL=chrome` to use Chrome). No browser
  download is needed.
* **Own servers and database:** the tests start a backend on port 8001 and a Vite server on 5174, so the development
  servers on 8000 / 5173 can keep running. The backend uses the database `procurement_assistant_e2e`, which
  `backend/scripts/seed_e2e.py` drops and seeds fresh on every run (it refuses any database whose name does not end
  in `_e2e`).
* **No AI quota:** every AI key is blanked for the test backend; the flow uses seeded, already-processed quotations.
* **Sign-in:** test values for that local database only (`E2E_EMAIL`, `E2E_PASSWORD`; defaults in the seed script).
* On a failure, a trace is kept in `frontend/test-results/`; open it with `npx playwright show-trace <file>`.
