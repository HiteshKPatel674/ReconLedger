# PaytmReconcile

Enterprise-style merchant billing, payment collection, and reconciliation platform built with **Django 5 / Django REST Framework**, **PostgreSQL**, **Celery/Redis**, and **React 19 / Vite**.

> **Status:** Local portfolio application — **PostgreSQL 19.0 backend suite `351/351` passing**, **frontend unit tests `19/19` passing**, **production build passing**, **`oxlint` `0` errors / `29` warnings**. Payments, Cash Received, and refunds operate in **merchant-recorded / development-simulation** mode without live external PSP webhooks.

---

## Architecture

```mermaid
flowchart LR
    UI["React 19 + Vite Dashboard"] -->|JWT Bearer / REST| API["Django 5 + DRF API"]
    API --> SVC["Domain Services\n(payments, invoices, reconciliation, voice)"]
    SVC --> DB[("PostgreSQL 19\n(myproject_db)")]
    API -->|/api/v1/health & /ready| OPS["Liveness / Readiness Probes"]
    SVC -.->|on_commit task dispatch| REDIS[("Redis Broker")]
    REDIS -.-> CELERY["Celery Worker\n(Imports & Reconciliation)"]
    SVC --> AI["Local OCR / Voice\n(EasyOCR, faster-whisper, Ollama)"]
```

### Core Financial Rules
- One `PaymentTransaction` maps to at most one `Invoice`; multiple transactions can settle a single invoice.
- All monetary calculations use `Decimal` and delegate to `payments/balances.py`.
- `applied_amount` is capped at canonical `outstanding`; excess is tracked in `unapplied_amount` / `REFUND_PENDING`.
- `PENDING` and `FAILED` transactions never count as captured receipts.
- Unlinked cash never reduces invoice outstanding balances.
- Row-level locks follow a strict order (`ReconciliationRecord → Invoice → PaymentTransaction → Refund`) with PostgreSQL-safe `select_for_update(of=('self',))` on nullable outer joins.
- Merchant-level tenant isolation is enforced server-side on all APIs.

---

## Repository Structure

```text
paytm_ai/
├── authentication/      # Custom email User, JWT auth, atomic registration
├── customers/           # Merchant profiles, customers, Customer Financials API
├── invoices/            # Multi-item invoices, draft/issue/cancel/paid lifecycle
├── payments/            # Payment requests, Cash Received, direct collection, imports, refunds
├── reconciliation/      # Deterministic matching engine, manual review, PG concurrency tests
├── bills/               # Bill image upload, EasyOCR extraction, manual review, invoice creation
├── dashboard/           # Merchant summary KPIs & review queue
├── reports/             # Financial reports, trends, overdue invoices, CSV export
├── notifications/       # Merchant notifications & read tracking
├── voice/               # Speech transcription, intent extraction, signed single-use execution
├── common/              # Financial audit log & health/readiness probes
├── config/              # Django settings, URLs, Celery config
├── scripts/data_migration/ # Read-only SQLite snapshot & preflight utilities
└── frontend/            # React 19 + Vite + Tailwind dashboard
```

---

## Local Setup

- **Prerequisites**: Python 3.12+, Node.js 20+, PostgreSQL 15+ (tested on PostgreSQL 19.0).
- **Optional local integrations**: Redis (only for non-eager Celery workers; core workflows work with `CELERY_TASK_ALWAYS_EAGER=True`) and Ollama (only for Voice AI intent parsing; Bill OCR uses EasyOCR + OpenCV independently). See `../LOCAL_SETUP_GUIDE.md` for Windows instructions.

### Backend Setup

```powershell
cd paytm_ai
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# Edit .env locally with your PostgreSQL DATABASE_URL (never commit .env)
python manage.py migrate
python manage.py runserver
```

### Frontend Setup

```powershell
cd paytm_ai\frontend
npm install
npm run dev
```

---

## Environment Variables (No Secrets Included)

| Variable | Purpose | Default / Note |
|---|---|---|
| `DATABASE_URL` | PostgreSQL or SQLite connection URI | Falls back to local SQLite if unset |
| `DEBUG` | Development flag | `True` locally; **must be `False`** in production |
| `SECRET_KEY` | Django signing key | Required ≥50 non-default chars when `DEBUG=False` |
| `ALLOWED_HOSTS` | Comma-separated hostnames | Required explicit list when `DEBUG=False` |
| `CORS_ALLOW_ALL_ORIGINS` | Wildcard CORS toggle | Must be `False` in production |
| `CORS_ALLOWED_ORIGINS` | Allowed frontend origins | Explicit list |
| `CSRF_TRUSTED_ORIGINS` | Trusted CSRF origins | Match TLS proxy hostnames |
| `CELERY_BROKER_URL` | Redis broker URL | `redis://localhost:6379/0` |
| `CELERY_TASK_ALWAYS_EAGER` | Run Celery tasks inline | Defaults to `DEBUG` |
| `THROTTLE_RATE_AUTH` / `VOICE` / `OCR` / `EXPORT` | DRF scoped rate limits | `60/minute` (auth/voice), `30/minute` (ocr/export) |
| `WHISPER_MODEL` / `VOICE_INTENT_MODEL` | Local voice model selection | `small` / `qwen3` |

---

## Key API Endpoints (under `/api/v1/`)

- **Ops**: `GET /health/` (liveness), `GET /ready/` (DB readiness)
- **Auth**: `POST /auth/register/`, `POST /auth/login/`, `POST /auth/token/refresh/`, `GET/PATCH /auth/me/`
- **Customers & Financials**: `GET/POST /customers/`, `GET/PATCH/DELETE /customers/<uuid>/`, `GET /customer-financials/`, `GET/PATCH /merchant/`
- **Invoices**: `GET/POST /invoices/`, `GET/PATCH/DELETE /invoices/<uuid>/`, `POST /invoices/<uuid>/issue/`, `POST /invoices/<uuid>/cancel/`, `POST /invoices/<uuid>/collect/`
- **Payments & Requests**: `GET/POST /payment-requests/`, `POST /payment-requests/<uuid>/confirm-cash/`, `POST /payment-requests/<uuid>/cancel/`, `GET /payment-requests/<uuid>/qr/`, `GET /payments/` (filterable by `customer`, `status`, `reconciliation_status`, `payment_method`, `start_date`, `end_date`, `search`, `invoice`), `GET /payments/summary/`, `POST /payments/import-statement/`, `GET /refunds/`, `GET /refunds/<uuid>/`
- **Reconciliation**: `GET /reconciliation/`, `POST /reconciliation/run/`, `POST /reconciliation/<uuid>/confirm/`, `POST /reconciliation/<uuid>/reject/`, `GET /reconciliation/summary/`
- **Bills, Reports, Notifications, Voice**: `/bills/`, `/reports/`, `/notifications/`, `/voice/transcribe/`, `/voice/interpret/`, `/voice/execute/`

---

## Running Tests

### PostgreSQL (Recommended — exercises row locking & concurrency)
Provision a dedicated empty test database owned by your app role (never run tests against your dev database):
```sql
CREATE DATABASE test_myproject_db OWNER paytm_user;
```
Then run:
```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test --keepdb --verbosity 1
```

### In-Memory SQLite (Fast unit/regression checks; skips PG-only concurrency tests)
```powershell
$env:DATABASE_URL="sqlite:///:memory:"
python manage.py test --verbosity 1
```

### Data Migration Utilities (Strictly Read-Only)
```powershell
python -m unittest scripts.data_migration.tests.test_snapshot scripts.data_migration.tests.test_preflight -v
```

### Frontend Checks
```powershell
cd frontend
npm test
npm run lint
npm run build
```

---

## Demo Mode, Workflows & Known Limitations

### Demo Mode
The interface surfaces calm **Demo Mode** notices to make local simulation boundaries explicit without overwhelming day-to-day workflows:
- **Refund workflow**: Overpayment refund obligations are created automatically during capped payment allocation/reconciliation. The Refund Details modal shows the reason, canonical financial breakdown, original payment/invoice/customer links, reconciliation summary, and persisted audit timeline. Processing a refund via the UI runs a **DEBUG-only internal ledger simulation** — it does **not** transfer money or prove bank settlement.
- **OCR workflow**: Bill image upload and extraction run locally using **EasyOCR + OpenCV** (EXIF orientation correction, contrast enhancement, denoising, heuristic field parsing). **Bill OCR does not require Ollama.** Original uploaded images and raw OCR snapshots are preserved. Low-confidence extractions (`<50%`) require manual correction before validation, and financial records are never created from unverified OCR output.
- **Voice AI workflow**: Uses local `faster-whisper` + **Ollama** (must be running locally for voice intent extraction). Financial voice actions require a 5-minute signed, single-use approval token.

### Explicitly Documented Limitations
- This is a **local portfolio project** — not deployed to production.
- Refund processing is **simulated**, not real bank/provider settlement.
- **No real PSP webhooks** (Paytm/Razorpay/etc.) are integrated.
- Handwritten bill OCR may misread noisy or cursive handwriting; **manual verification is required** for low-confidence fields.
- **Redis** and **Ollama** are **optional** local dependencies; Ollama must be running locally for Voice AI features that depend on it.
- Historical SQLite migration exceptions (`db.sqlite3` → PostgreSQL) have **not** been silently corrected and remain gated on owner disposition.

### Screenshots
Authenticated workspace screenshots should be captured locally after signing in with your merchant account (do not commit customer PII or private bill images). See `../FINAL_BROWSER_QA_REPORT.md` for verified `/login` checks and viewport results.

### Future Improvements
- Real payment/refund provider integrations with webhook signature verification.
- Immutable append-only reconciliation history table (`TD-03`) and conditional unique constraint on notifications (`TD-04`).
- React component-level test harness (Vitest/Testing Library) and Playwright E2E suite.
- Production WSGI/ASGI server (e.g. Gunicorn), TLS/HSTS domain configuration, CI/CD, monitoring, and backup/restore drills.

## Security & Operational Notes

- `.env`, SQLite databases (`*.sqlite3`), uploaded `media/`, local dumps (`data.json`), virtual environments, and logs are excluded via `.gitignore` and `.dockerignore`.
- Development simulators (`/api/v1/simulate/` and `/api/v1/refunds/<uuid>/process/`) return `404` when `DEBUG=False`.
- Before deploying to production, configure a production WSGI/ASGI server (e.g. Gunicorn), TLS termination, external secret management, live Redis/Celery workers, automated backups/restores, and real payment-provider webhooks.
