# PaytmReconcile

### A Full-Stack Financial Operations & Payment Reconciliation Platform

PaytmReconcile is a full-stack application built to simplify how businesses manage invoices, track customer payments, monitor outstanding balances, and reconcile incoming transactions.

The idea behind this project is straightforward: financial operations should be easier to understand, easier to track, and less dependent on manual calculations.

Instead of managing invoices, payments, refunds, and reconciliation records across different places, merchants can use one workspace to monitor their financial activity and investigate discrepancies.

I built PaytmReconcile to explore the engineering challenges behind financial software, particularly transaction integrity, payment allocation, merchant-level data isolation, and accurate financial calculations.

> **Project status:** Local portfolio project. The backend and frontend test suites have passed their latest recorded verification runs. Payment and refund workflows currently use internal records and development simulations, not live payment-provider settlement.

---

## What Can You Do With PaytmReconcile?

### 1. Customer Management
- Create, update, and manage customer profiles.
- Search customers by name, email, or phone number.
- View customer-wise financial activity.
- Track invoices, payments, and outstanding balances for individual customers.

### 2. Invoice Management
- Create invoices with multiple line items.
- Manage invoice statuses, including Draft, Issued, Overdue, Paid, and Cancelled.
- Track invoice totals and outstanding balances.
- Associate multiple payments with a single invoice.

### 3. Payment Management
- Record and track payment transactions.
- Filter payments by customer, status, payment method, reconciliation status, invoice, and date range.
- View customer-wise payment summaries.
- Distinguish between applied and unapplied payment amounts.
- Import bank statements for reconciliation workflows.

### 4. Payment Reconciliation
- Match incoming payments against outstanding invoices.
- Support exact and rule-based matching.
- Identify unmatched transactions.
- Review, confirm, or reject reconciliation suggestions.
- Maintain associated reconciliation history.

### 5. Refund Management
- Identify overpayments and excess payment amounts.
- Track refund obligations.
- View the original payment, invoice, and customer information.
- Understand how refund amounts are calculated.
- Maintain internal refund records and financial breakdowns.

### 6. Financial Dashboard & Reports
- Monitor key financial metrics.
- Track outstanding receivables.
- View payment trends and reconciliation summaries.
- Review financial activity through charts and visual summaries.
- Generate reports and CSV exports.

### 7. Bill Management & OCR
- Upload bill images.
- Extract relevant information using EasyOCR and OpenCV.
- Review and correct extracted information before creating financial records.

### 8. Voice-Assisted Workflows
- Local speech transcription using faster-whisper.
- Intent extraction using Ollama.
- Approval-based execution for supported financial voice actions.

### 9. Notifications
- Receive merchant-level notifications.
- Track read and unread notifications.
- View updates related to financial activity.

---

## Technology Stack

| Layer | Technologies |
|---|---|
| Backend | Python, Django 5, Django REST Framework |
| Frontend | React 19, Vite |
| Styling | Tailwind CSS |
| Database | PostgreSQL |
| Authentication | JWT |
| Background Processing | Celery, Redis |
| Financial Calculations | Python Decimal |
| Charts | Recharts |
| OCR | EasyOCR, OpenCV |
| Speech Processing | faster-whisper |
| Local LLM | Ollama |
| Testing | Django Test Framework, Node.js Tests |
| Version Control | Git, GitHub |

---

## Architecture

The application follows a frontend-backend architecture. React handles the user interface, while Django REST Framework exposes APIs for financial operations and business logic.

```mermaid
flowchart TB
    U[Merchant / User] --> FE[React Frontend]
    FE --> API[Django REST Framework API]

    API --> AUTH[Authentication]
    API --> CUST[Customer Management]
    API --> INV[Invoice Management]
    API --> PAY[Payment Management]
    API --> REC[Reconciliation Engine]
    API --> REF[Refund Management]
    API --> REP[Reports and Dashboard]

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

---

## Financial Integrity & Business Rules

One of the most important parts of this project is getting the financial calculations right.

A payment system cannot simply add and subtract amounts without considering payment status, invoice allocation, refunds, and outstanding balances.

PaytmReconcile follows these core rules:

1. **One payment, at most one invoice:** A payment transaction can be allocated to no more than one invoice.
2. **Multiple payments per invoice:** An invoice can be settled using multiple payment transactions.
3. **Outstanding balance protection:** New payment allocations cannot exceed the invoice's canonical outstanding balance.
4. **Unapplied excess:** Excess payment amounts are tracked separately instead of being incorrectly allocated to another invoice.
5. **Payment status awareness:** Pending and failed transactions are excluded from settled payment totals.
6. **Unlinked payments:** A captured payment without an invoice does not reduce invoice outstanding balances.
7. **Decimal precision:** Financial calculations use Python's `Decimal` instead of binary floating-point arithmetic.
8. **Merchant isolation:** Merchants can access only records belonging to their authorized business.
9. **Concurrency protection:** Financial allocation paths use database transactions and row-level locking where required.
10. **Auditability:** Financial and reconciliation operations maintain associated audit information.

The canonical financial balance logic is maintained in:

```text
payments/balances.py
```

---

## Getting Started

The following instructions explain how to run the project locally on Windows.

### Prerequisites

Install the following:

- Python 3.12+
- Node.js 20+
- PostgreSQL
- Git

Optional services:

- Redis — required for non-eager Celery background processing.
- Ollama — required for local voice intent extraction.

### 1. Clone the Repository

```bash
git clone https://github.com/HiteshKPatel674/paytm_ai.git

cd paytm_ai
```

### 2. Create a Virtual Environment

```powershell
python -m venv venv

.\venv\Scripts\Activate.ps1
```

### 3. Install Backend Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment Variables

Create a local environment file from the example:

```powershell
Copy-Item .env.example .env
```

Update `.env` with your local configuration.

Example configuration:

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

**Important:** These are example values. Configure the database credentials and secret key for your own environment. Never commit your actual `.env` file.

### 5. Apply Database Migrations

Make sure PostgreSQL is running and the configured database exists.

```bash
python manage.py migrate
```

### 6. Create a Superuser

Optional, if you need access to Django Admin:

```bash
python manage.py createsuperuser
```

### 7. Start the Backend

```bash
python manage.py runserver
```

Backend:

`http://127.0.0.1:8000/`

### 8. Start the Frontend

Open another terminal:

```bash
cd frontend

npm install

npm run dev
```

Frontend:

`http://localhost:5173/`

---

## API Overview

Application APIs are organized under:

`/api/v1/`

| Module | Endpoint | Purpose |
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
| Reports | `/reports/` | Financial reports |
| Notifications | `/notifications/` | Merchant notifications |
| Bills | `/bills/` | Bill upload and OCR |
| Voice | `/voice/` | Voice-assisted workflows |
| Health | `/health/` | Application liveness |
| Readiness | `/ready/` | Database readiness |

### Customer-wise Payment Filtering

The payment listing API supports multiple filters that can be combined.

```http
GET /api/v1/payments/
```

Supported query parameters:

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

```http
GET /api/v1/payments/?customer=<customer_uuid>&status=SUCCESS
```

This allows merchants to view payments associated with a particular customer without manually searching through the entire payment ledger.

---

## Testing & Verification

Testing is particularly important for this project because financial operations must behave consistently.

### Backend

Run Django system checks:

```bash
python manage.py check
```

Check migration consistency:

```bash
python manage.py makemigrations --check --dry-run
```

Run backend tests:

```bash
python manage.py test --keepdb --verbosity 1
```

Use a dedicated test database. Do not run tests against your development database.

### Frontend

```bash
cd frontend

npm test

npm run lint

npm run build
```

### Latest Recorded Verification

The following results are from the latest reported verification run:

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

These are recorded results, not a guarantee that every environment will produce identical results. Run the commands above to verify the current checkout.

---

## Limitations & Engineering Trade-offs

PaytmReconcile is a local portfolio project, not a fully deployed production financial platform. There are several areas where the current implementation has limitations.

I have documented these rather than presenting simulated or partially verified functionality as production-grade infrastructure.

### 1. No Live Payment Provider Integration

Payment transactions are currently recorded through internal workflows and development simulators.

There is no live integration with Paytm, Razorpay, Stripe, or another payment provider.

**Impact:** The application does not independently verify whether money has actually settled in a bank account.

### 2. Refunds Are Internally Recorded

Refund workflows update the application's internal financial records.

**Impact:** A refund marked as completed in the application does not mean that money has actually been transferred back to the customer.

### 3. Background Services Require Local Dependencies

Redis and Ollama are external local dependencies for certain workflows.

**Impact:** Features that depend on these services may not work when the corresponding service is unavailable.

### 4. OCR Is Not Always Accurate

Handwritten bills, low-resolution images, and unclear documents can lead to incorrect OCR extraction.

**Impact:** Extracted information should be reviewed before it is used to create financial records.

### 5. Historical Data Requires Manual Review

The legacy SQLite database contains historical financial inconsistencies.

These records have not been silently corrected or automatically promoted into the PostgreSQL database.

**Impact:** Historical migration requires explicit review and approval of the identified exceptions.

### 6. Production Infrastructure Is Not Implemented

The current focus is local development and project completion.

Production hosting, monitoring, automated backups, and disaster recovery are outside the current scope.

### 7. Some Audit Workflows Can Be Improved

The current reconciliation history maintains associated audit information, but a fully immutable, append-only financial event ledger would provide stronger historical traceability.

---

## Future Roadmap

There are several meaningful ways this project could evolve.

I would prioritize improvements that strengthen financial correctness and reliability before adding more visual features.

| Priority | Feature | Why It Matters |
|---|---|---|
| High | Payment provider integration | Verify actual payment events through signed webhooks |
| High | Immutable financial event ledger | Preserve a trustworthy history of financial changes |
| High | Automated backup and recovery | Protect important financial records |
| High | End-to-end testing | Validate complete frontend-to-backend workflows |
| Medium | Notification idempotency | Prevent duplicate financial notifications |
| Medium | Advanced reconciliation rules | Improve matching accuracy for complex bank statements |
| Medium | Multi-currency support | Support businesses handling multiple currencies |
| Medium | Scheduled recurring invoices | Reduce manual invoice creation |
| Medium | Advanced analytics | Provide deeper insights into receivables and cash flow |
| Low | Exportable audit reports | Make financial reviews easier |
| Low | Improved OCR confidence handling | Make document extraction more transparent |

These are possible future enhancements, not features currently claimed as implemented.

---

## Screenshots

Screenshots of the application can be added here.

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

Only add screenshots that exist in the repository. Remove customer names, email addresses, phone numbers, and other sensitive information before publishing.

---

## What I Learned Building This Project

Building PaytmReconcile helped me explore several practical backend engineering challenges:

- Designing REST APIs using Django REST Framework.
- Structuring business logic across models, serializers, views, and services.
- Implementing merchant-level data isolation.
- Handling financial calculations using Decimal arithmetic.
- Managing database transactions and concurrent payment allocations.
- Designing payment and invoice relationships.
- Building reconciliation workflows and handling unmatched transactions.
- Writing regression tests for financial edge cases.
- Integrating background processing and local AI-assisted workflows.
- Connecting a React frontend with a Django backend.

The biggest lesson was that building financial software is not just about implementing CRUD operations. The difficult part is maintaining consistency when transactions, allocations, refunds, and concurrent requests interact.

---

## Author

**Hitesh Kumar Patel**

GitHub: [@HiteshKPatel674](https://github.com/HiteshKPatel674)

Repository: [PaytmReconcile](https://github.com/HiteshKPatel674/paytm_ai)

---

## License

This project is currently maintained as a personal portfolio project. No open-source redistribution license has been specified yet.
