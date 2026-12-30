
# PaytmReconcile

### A Full-Stack Financial Operations & Payment Reconciliation Platform

PaytmReconcile is a full-stack financial operations platform designed to help merchants manage invoices, collect payments, track customer-wise transactions, and reconcile incoming payments against outstanding receivables.

It brings billing, payment tracking, automated reconciliation, refund management, and financial reporting into one unified workspace.

**Project Status:** Local portfolio application. Backend and frontend test suites pass, and the production frontend build succeeds. Payment and refund workflows use merchant-recorded transactions and development simulations; no live payment-provider settlement is claimed.

---

## Overview

Managing invoices, payments, outstanding balances, and reconciliation exceptions across multiple customers can become complicated.

PaytmReconcile addresses this by providing a centralized merchant workspace where financial transactions can be recorded, tracked, reconciled, and reviewed with clear allocation and audit information.

### Key Features

- **Merchant Authentication & Isolation**
  - JWT-based authentication.
  - Merchant-scoped data access.
  - Server-side tenant isolation.

- **Customer Management**
  - Create, update, and manage customer profiles.
  - Search customers by name, email, and phone number.
  - View customer-wise financial activity.

- **Invoice Management**
  - Create invoices with multiple line items.
  - Manage invoice lifecycle: Draft, Issued, Overdue, Paid, and Cancelled.
  - Track invoice totals, outstanding balances, and payments.

- **Payment Management**
  - Record payment transactions.
  - Filter payments by customer, status, reconciliation status, payment method, invoice, and date range.
  - Track applied and unapplied amounts.
  - View customer-wise payment summaries.
  - Import bank statements.

- **Automated Payment Reconciliation**
  - Match incoming payments against invoices.
  - Support exact and rule-based matching.
  - Review unmatched transactions.
  - Confirm or reject reconciliation suggestions.
  - Maintain reconciliation audit history.

- **Refund Management**
  - Identify payment overpayments.
  - Track refund obligations.
  - Display original payment, invoice, and customer details.
  - Maintain transparent financial breakdowns and refund history.

- **Financial Dashboard & Reporting**
  - Monitor key financial metrics.
  - Track outstanding receivables.
  - View payment trends and reconciliation summaries.
  - Generate financial reports and CSV exports.

- **Bill Management & OCR**
  - Upload bill images.
  - Extract information using EasyOCR and OpenCV.
  - Review and correct extracted fields before creating financial records.

- **Voice Assistance**
  - Local speech transcription using faster-whisper.
  - Intent extraction using Ollama.
  - Signed, single-use approval tokens for financial voice actions.

- **Notifications**
  - Merchant notifications.
  - Read/unread tracking.
  - Financial activity updates.

---

## Technology Stack

| Layer | Technologies |
|---|---|
| Backend | Python, Django 5, Django REST Framework |
| Frontend | React 19, Vite |
| Styling | Tailwind CSS |
| Database | PostgreSQL |
| Authentication | JWT |
| Background Tasks | Celery, Redis |
| Data Validation | Django Serializers, Pydantic where applicable |
| Charts | Recharts |
| OCR | EasyOCR, OpenCV |
| Speech Processing | faster-whisper |
| Local LLM | Ollama |
| Testing | Django Test Framework, Node.js tests |
| Version Control | Git, GitHub |

---

## Architecture

```mermaid
flowchart TB
    U[Merchant / User] --> FE[React Frontend]
    FE --> API[Django REST Framework API]

    API --> AUTH[Authentication & Authorization]
    API --> CUST[Customer Management]
    API --> INV[Invoice Management]
    API --> PAY[Payment Management]
    API --> REC[Reconciliation Engine]
    API --> REF[Refund Management]
    API --> REP[Reports & Dashboard]

    AUTH --> DB[(PostgreSQL)]
    CUST --> DB
    INV --> DB
    PAY --> DB
    REC --> DB
    REF --> DB
    REP --> DB

    API --> TASK[Celery Tasks]
    TASK --> REDIS[(Redis)]

    API --> OCR[EasyOCR / OpenCV]
    API --> VOICE[faster-whisper / Ollama]
```

### Repository Structure

```text
paytm_ai/
│
├── ai_engine/
├── analytics/
├── authentication/
├── bills/
├── common/
├── config/
├── customers/
├── dashboard/
├── docs/
├── frontend/
├── invoices/
├── notifications/
├── payments/
├── reconciliation/
├── reports/
├── scripts/
│   └── data_migration/
├── voice/
│
├── .dockerignore
├── .env.example
├── .gitignore
├── Dockerfile
├── README.md
├── manage.py
└── requirements.txt
```

---

## Core Financial Rules

Financial correctness is a central design principle of PaytmReconcile.

The application follows these rules:

1. **One payment, at most one invoice:** A `PaymentTransaction` can be allocated to no more than one invoice.
2. **Multiple payments per invoice:** An invoice can be settled through multiple payment transactions.
3. **Canonical outstanding balance:** Payment allocation is capped at the invoice's outstanding balance.
4. **Unapplied excess:** Any excess payment amount is tracked separately rather than incorrectly reducing another invoice's outstanding balance.
5. **Payment status matters:** `PENDING` and `FAILED` transactions are excluded from captured payment totals.
6. **Unlinked cash:** A captured payment without an invoice does not reduce invoice outstanding balances.
7. **Decimal arithmetic:** Financial calculations use Python `Decimal` rather than binary floating-point arithmetic.
8. **Merchant isolation:** Users can access only financial records belonging to their authorized merchant.
9. **Concurrency protection:** Financial allocation paths use database transactions and row-level locking where required.
10. **Auditability:** Financial and reconciliation actions maintain associated audit information.

The central financial balance logic is maintained in:

```text
payments/balances.py
```

---

## Local Setup

### Prerequisites

Install the following:

- Python 3.12+
- Node.js 20+
- PostgreSQL 15+
- Git

Optional dependencies:

- Redis — for non-eager Celery background processing.
- Ollama — for local voice intent extraction.

### 1. Clone the Repository

```bash
git clone https://github.com/HiteshKPatel674/paytm_ai.git

cd paytm_ai
```

### 2. Create a Python Virtual Environment

```bash
python -m venv venv

.\venv\Scripts\Activate.ps1
```

### 3. Install Backend Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables

Copy the example environment file:

```powershell
Copy-Item .env.example .env
```

Update `.env` with your local configuration.

Example:

```env
DEBUG=True

SECRET_KEY=replace-with-your-own-local-secret-key

DATABASE_URL=postgresql://paytm_user:your_password@127.0.0.1:5432/myproject_db

ALLOWED_HOSTS=localhost,127.0.0.1

CORS_ALLOW_ALL_ORIGINS=False

CORS_ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173

CELERY_BROKER_URL=redis://localhost:6379/0

CELERY_TASK_ALWAYS_EAGER=True
```

Never commit your actual `.env` file or secrets.

### 5. Apply Database Migrations

Ensure PostgreSQL is running and the configured database exists.

```bash
python manage.py migrate
```

### 6. Create a Superuser (Optional)

```bash
python manage.py createsuperuser
```

### 7. Start the Backend Server

```bash
python manage.py runserver
```

Backend:

```text
http://127.0.0.1:8000/
```

---

## Frontend Setup

Open another terminal:

```bash
cd frontend
```

Install dependencies:

```bash
npm install
```

Start the development server:

```bash
npm run dev
```

Frontend:

```text
http://localhost:5173/
```

---

## API Overview

All application APIs are organized under:

```text
/api/v1/
```

| Module | Endpoint | Description |
|---|---|---|
| Authentication | `/auth/register/` | Merchant registration |
| Authentication | `/auth/login/` | User login |
| Authentication | `/auth/token/refresh/` | Refresh JWT |
| Authentication | `/auth/me/` | Current user profile |
| Customers | `/customers/` | Customer management |
| Customer Financials | `/customer-financials/` | Customer financial summaries |
| Invoices | `/invoices/` | Invoice management |
| Payments | `/payments/` | Payment listing and filtering |
| Payment Summary | `/payments/summary/` | Payment summary |
| Payment Requests | `/payment-requests/` | Payment request management |
| Refunds | `/refunds/` | Refund management |
| Reconciliation | `/reconciliation/` | Reconciliation records |
| Reconciliation Summary | `/reconciliation/summary/` | Reconciliation metrics |
| Reports | `/reports/` | Financial reports |
| Notifications | `/notifications/` | Merchant notifications |
| Bills | `/bills/` | Bill upload and OCR |
| Voice | `/voice/` | Voice-assisted workflows |
| Health | `/health/` | Application liveness |
| Readiness | `/ready/` | Database readiness |

### Payment Filtering

The payment listing endpoint supports server-side filtering using:

```text
GET /api/v1/payments/
```

Supported query parameters include:

```text
customer
status
reconciliation_status
payment_method
start_date
end_date
search
invoice
ordering
```

Example:

```text
/api/v1/payments/?customer=<customer_uuid>&status=SUCCESS
```

---

## Testing & Verification

### Backend Checks

```bash
python manage.py check

python manage.py makemigrations --check --dry-run
```

Run the backend test suite against a dedicated PostgreSQL test database:

```bash
python manage.py test --keepdb --verbosity 1
```

Do not run tests against your development database.

### Frontend Tests

```bash
cd frontend

npm test

npm run lint

npm run build
```

### Latest Recorded Verification

| Verification | Result |
|---|---|
| PostgreSQL backend suite | 351/351 passed |
| Customer payment filtering tests | 7/7 passed |
| Migration preflight tests | 7/7 passed |
| Frontend unit tests | 19/19 passed |
| Django system check | Passed |
| Migration consistency check | Passed |
| Frontend lint | 0 errors |
| Frontend production build | Passed |

These are recorded results from the latest reported verification run. Re-run the commands above to reproduce them in your environment.

---

## Demo Mode & Known Limitations

PaytmReconcile is currently a local portfolio application.

The following limitations are intentional and documented:

- Payment simulator transactions are development data and do not confirm actual bank or payment-provider settlement.
- Refund processing updates the internal financial ledger; it does not transfer money through an external provider.
- No live Paytm, Razorpay, or other payment-provider webhooks are integrated.
- Bill OCR may misread handwritten or low-quality images. Manual verification is required where extraction confidence is low.
- Voice intent extraction requires Ollama to be running locally.
- Redis is required for non-eager background task processing.
- Historical SQLite migration exceptions have not been silently corrected or promoted into PostgreSQL.
- Production deployment, live payment integrations, and external settlement verification are outside the current project scope.

---

## Future Improvements

Potential future enhancements include:

- Real payment-provider integrations and signed webhook verification.
- Immutable append-only reconciliation history.
- Expanded notification idempotency guarantees.
- Frontend component and end-to-end testing.
- Production deployment, monitoring, and backup/restore automation.

---

## Screenshots

Add sanitized screenshots of the application here.

Suggested screenshots:

- Login and merchant registration
- Financial dashboard
- Customer financial profile
- Customer-filtered payment ledger
- Invoice management
- Reconciliation workspace
- Refund detail view
- Reports and analytics

Example:

```markdown
![Dashboard](docs/screenshots/dashboard.png)

![Payments](docs/screenshots/payments.png)

![Reconciliation](docs/screenshots/reconciliation.png)
```

Only include screenshots that actually exist in the repository. Do not commit real customer information or private bill images.

---

## Author

**Hitesh Kumar Patel**

GitHub: [@HiteshKPatel674](https://github.com/HiteshKPatel674)

---

## License

This project is currently maintained as a personal portfolio project. Licensing terms can be added separately if the repository is intended for redistribution or reuse.
