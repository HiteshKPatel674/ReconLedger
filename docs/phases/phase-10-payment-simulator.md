# Phase 10: Development Payment Simulator & End-to-End Reconciliation

## Overview
Phase 10 introduces a robust, development-only payment simulation capability. This allows for end-to-end testing of the reconciliation lifecycle—including exact matches, partial payments, overpayments, and unmatched transactions—without needing to integrate a real payment provider or utilize real funds.

## Architecture

The simulator is strictly gated and cannot be accessed in production:
1. **Endpoint**: `POST /api/v1/payments/simulate/`
2. **Environment Restriction**: Returns `404 Not Found` if `settings.DEBUG` is False.
3. **Authentication**: Mandatory JWT authentication (`IsAuthenticated`).
4. **Merchant Isolation**: The simulator derives the merchant identity solely from the authenticated user. It will reject attempts to create a payment against another merchant's invoice.

## Components Added

### Backend
- **`DevelopmentPaymentSimulateSerializer`**: Validates simulated transaction payload (`amount`, `transaction_reference`, `status`, `invoice`).
- **`DevelopmentPaymentSimulateView`**: The core API view for creating simulated `PaymentTransaction` records.
- **`PaymentTransactionSerializer`**: Enhanced to return `reconciliation_state` and `match_type` by querying the associated `ReconciliationRecord`.

### Frontend
- **`SimulatePaymentModal`**: A user-friendly modal in the `Payments` page for developers to generate transactions. Includes a "Generate Random Reference" utility.
- **`Payments` Page**: Upgraded to display reconciliation states and a "DEVELOPMENT MODE" warning banner.

## Testing & Validation
All simulated payments are funnelled through the exact same business logic as real payments. When a simulated payment with status `SUCCESS` is created, it automatically triggers `run_reconciliation_for_merchant(merchant)`. 

The test suite enforces:
- `DEBUG=False` unavailability.
- Strict merchant isolation (cannot pay cross-merchant invoices).
- Integrity constraints (unique transaction references).
- Financial state correctness (invoices only marked PAID on exact matches).
