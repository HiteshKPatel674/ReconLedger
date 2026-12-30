# PaytmReconcile Project Progress

**Last updated:** 2026-12-09  
**Project status:** Active development. The tasks below record work completed in this project chat; completion of these tasks does not mean the system is production-ready.

## Completed work

### Codebase audit and learning baseline

- Completed a read-only technical audit of the Django/DRF backend, React frontend, data model, payment and reconciliation flows, Celery/Redis setup, APIs, security posture, tests, and failure handling.
- Added the audit reports at the workspace root: `PROJECT_ARCHITECTURE.md`, `FEATURE_COMPLETION_MATRIX.md`, `TECHNICAL_DEBT.md`, `PROJECT_COMPLETION_ROADMAP.md`, and `API_INVENTORY.md`.
- The audit found production-readiness gaps that remain tracked in `TECHNICAL_DEBT.md`; this progress log does not mark those unrelated tasks complete.

### Phase 1 — Fix existing backend test errors

- Fixed invoice creation validation so item values and the calculated invoice total are checked before database writes. Invalid negative totals now return a meaningful API 400 response instead of surfacing a database constraint error. Existing database constraints were retained.
- Added coverage for negative total validation and API error structure, zero-total acceptance under the current nonnegative business rule, and valid positive invoice creation.
- Pinned the already-declared XLSX engine dependency to `openpyxl==3.1.5` and installed it into the project virtual environment.
- Verification: invoice tests **18 passed**; statement adapter/import tests **14 passed**; full backend suite **242 passed**.

### Phase 2A — Notification migration investigation

- Compared the notification model, migration history, configured local database schema, and existing values.
- Confirmed the only drift was the `REFUND_PROCESSED` model choice missing from migration state. No field, index, default, nullability, relation, or constraint changes were needed; no data migration was required.
- Captured the investigation and safety assessment in the workspace-root `NOTIFICATION_MIGRATION_REVIEW.md`.

### Phase 2B — Implement notification migration

- Generated `notifications/migrations/0002_alter_notification_notification_type.py` through Django's normal migration workflow. It contains one `AlterField`, depends on `0001_initial`, keeps `max_length=50`, and includes all nine choices.
- Inspected generated SQLite SQL: Django reported `(no-op)`; the migration changes migration state, not the physical notification table.
- Applied migration `0002` **only** to the local development SQLite database at `paytm_ai/db.sqlite3`. No remote or production database was touched.
- Updated the review report and marked TD-08 resolved locally. Other environments still need the migration through their normal release process.
- Verification: `showmigrations notifications` shows `0001` and `0002` applied; `makemigrations --check --dry-run` reports `No changes detected`; `manage.py check` reports no issues; notification lifecycle/API test **1 passed**.
- Verified after migration that the local database still contains **99 notifications**, including all **3 `REFUND_PROCESSED`** rows.

## Current verification snapshot

| Check | Latest result |
|---|---|
| Full backend suite | 242 passed (2026-12-08) |
| Invoice suite | 18 passed |
| Bank statement import-related tests | 14 passed |
| Notification lifecycle/API test | 1 passed after migration |
| Notification migration drift | Resolved locally; no model changes pending |
| Django system check | Passed with no issues |
| Frontend lint | Previous audit result remains unverified; process output was unavailable |
| Production readiness | Not established; see P0/P1 items in `TECHNICAL_DEBT.md` and release gates in `PROJECT_COMPLETION_ROADMAP.md` |

### Phase 3.1 and Phase 3.2 — Payment application and canonical balances

- Preserved the approved relationship: one payment transaction links to at most one invoice; an invoice can have multiple partially applied transactions; unapplied excess remains identifiable. No payment M2M or `PaymentAllocation` model was introduced.
- Added `payments/balances.py` for shared Decimal gross, applied, unapplied, refund, net-applied, outstanding, overpayment, and pending-refund values. Updated ingestion, automatic/manual reconciliation, development refund processing, voice payment creation, and invoice/customer/dashboard/report/reconciliation/notification balance readers to use the shared contract.
- Application writes cap the applied amount to current invoice outstanding and create a pending refund obligation for excess. Successful refunds are attributed to unapplied funds first; failed/cancelled refunds are excluded from pending/refunded totals. Reconciliation recalculates invoice status after refund processing.
- Added/updated balance and related domain tests. The 10-test Phase 3.1 contract module passes. Payment/refund (85), reconciliation (75), and invoice/customer/dashboard/report (52) focused suites passed before the final small helper/test-lock-order adjustment. Final full backend suite: **252 passed** in 290.446 seconds (`manage.py test --verbosity 1`).
- No model schema, migrations, dependencies, local database records, or remote/production databases were changed in Phase 3.2. Test DB is in-memory SQLite, so PostgreSQL row-lock behavior is not verified.
- `PHASE_3_2_PAYMENT_APPLICATION_AND_BALANCE_REPORT.md` records calculations, execution paths, changed-file scope, test status, and residuals. `manage.py check` reports no issues and `makemigrations --check --dry-run` reports no changes. TD-02, TD-11, TD-15, TD-16 and TD-17 remain open or partially addressed; production readiness is not established.

## Next work

1. Review Phase 3.2 final verification and residual concurrency/data-integrity notes.
2. Keep Phase 3.3 refund/provider lifecycle redesign separate; it has not started here.
3. When another database environment is introduced, apply and verify notification migration `0002` there as part of that environment's deployment; the migration was applied only to local development.
4. Re-run relevant tests and checks after each approved implementation phase, and update this file with dated results.

## Scope notes

- This file records milestones and verification results, not a guarantee that every project feature is complete.
- The original `docs/current-state.md` describes an earlier project phase and test count; use this file and the linked audit reports for the later audit/fix/migration work recorded above.

## Phase 3.2 consolidated financial integrity remediation — 2026-12-10

**Status: Code changes and disposable-database verification complete; closure gates remain open.** Historical local data remains unchanged pending approval.

- Revalidated the local SQLite target through effective Django settings and rechecked the previously audited anomaly counts in read-only mode. Created root-level `PHASE_3_2_REMEDIATION_DRY_RUN.md` with anonymized row aliases, available provenance, conditional proposals, backup/rollback, and approval gates. No persistent record was modified.
- Added `payments.0007_paymenttransaction_payments_paymenttransaction_applied_bounds_and_more.py` with three payment application constraints. It was generated and verified through disposable test database migration only; it has **not** been applied to local development because historical rows violate two constraints.
- Added ingestion payload conflict checks and unique-key race recovery; invoice/merchant/customer/currency validation; open-request reservation, expiry callback checks and encoded UPI URI; refund amount/status validation and full-refund status projection; refund-aware reconciliation candidate balance; global reconciliation-record → invoice → payment → refund lock acquisition order in the inspected service paths.
- Canonical portfolio balances now classify legacy unlinked captures and draft/cancelled-invoice captures as unapplied portfolio funds. Dashboard money values serialize as two-decimal strings; reports distinguish period receipts from as-of balances, and CSV financial exports exclude draft/cancelled invoices.
- Focused results: payment/refund suite **27 passed**; reconciliation suite **57 passed**; corrected case rerun **7 passed**. An intermediate combined run exposed test fixture/API-contract adjustments and was not a pass. Final full backend suite: **261 passed**, 326.019 seconds; `OK`.
- Remaining closure gates: explicit business-owner approval and execution of historical correction; safe application of `payments.0007` after cleanup; PostgreSQL concurrency/integration verification; reconciliation audit-history deletion semantics; API client compatibility review for dashboard amount strings; and Phase 3.3 provider refund lifecycle (out of scope).
- See `PHASE_3_2_CONSOLIDATED_REMEDIATION_REPORT.md` for the final changed-file list, stage-by-stage results, and closure recommendation.

## Phase 3.2.3 code-level financial integrity remediation — 2026-12-10

**Status: Code-level work partially complete; historical approval and PostgreSQL verification gates remain open.** See root-level `PHASE_3_2_3_CODE_REMEDIATION_REPORT.md`.

- Reconciliation now uses per-invoice/per-unmatched-payment atomic units and the source-reviewed record → invoice → payment → refund lock order. Confirmation releases manual row locks before its follow-up scan. Rejected records/audit logs are preserved when a different candidate is considered.
- Refund-aware candidate retrieval covers partial and full refunds. Refund processing rejects invalid/repeated terminal transitions and over-refunds; partial refunds retain payment `SUCCESS`, while fully refunded captured amounts mark payment `REFUNDED` and reopen invoice balances.
- Draft/cancelled invoices are excluded from reconciliation and expected portfolio totals; payment application checks merchant, currency, bounds, and specified customer identity.
- Added PostgreSQL-only concurrency tests; PostgreSQL/Docker was unavailable, so those tests were not run against PostgreSQL. SQLite does not verify row-lock behavior.
- No persistent database writes, migrations, or source configuration changes were made. `payments.0007` remains unapplied. Historical anomalies remain unchanged and approval-gated.
- Final verification: **271 tests run: 268 passed, 3 PostgreSQL-only tests skipped** on SQLite. `manage.py check` reported no issues; `makemigrations --check --dry-run` detected no changes; read-only `showmigrations payments` showed 0001–0006 applied and 0007 unapplied. Python compilation passed.
- Recommendation is **B — code-level remediation partially complete** until PostgreSQL verification and approved historical remediation are completed. Phase 3.3 has not started.

## Customer Financials — 2026-12-10

**Status: Implemented; focused backend and frontend logic tests pass. PostgreSQL verification pending.** Detailed evidence and local PostgreSQL commands are in `CUSTOMER_FINANCIALS_IMPLEMENTATION_REPORT.md`.

- Added dedicated customer financials navigation/page and merchant-scoped backend summary API with server-computed totals, search, filters, sort, pagination, invoice counts, and last payment time.
- Expanded customer detail with canonical invoice balances, payment statuses, refund details, overdue value when a due date exists, and successful payment count.
- Extended the existing invoice modal for customer-prefilled, multi-item draft or issued invoice creation with backend tax/discount calculation.
- Added invoice-specific collection using a locked current balance, canonical payment ingestion, idempotency key, and overpayment rejection. Payment UI is explicit that it records funds already received and does not initiate provider settlement.
- Focused backend tests: 13 passed, 1 PostgreSQL-only concurrency test skipped on isolated in-memory SQLite. Existing Cash Received endpoint tests passed on that same test database. Full backend suite before the final full-collection lifecycle adjustment: 309 run, 304 passed, 4 PostgreSQL-only skips, and one unrelated snapshot utility test failed at a timestamp boundary (that test passed in isolation). Focused tests after the lifecycle adjustment: 13 passed, 1 PostgreSQL-only skip. Frontend: 11 Node tests passed, lint passed with existing warnings, and Vite build passed.
- The local Windows PostgreSQL connection was confirmed by the user. This runner cannot reach that host and did not claim PostgreSQL runtime verification. No migration or application database data was changed.
- The complete backend suite and PostgreSQL concurrency/Cash Received tests remain to be run locally using Django's separate test database.
