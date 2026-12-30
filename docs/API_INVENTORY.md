# API Inventory Addendum — Customer Financials

This file records the customer-financial endpoints added in the Customer Financials implementation. All endpoints require an authenticated merchant user and scope data to that user's merchant.

## `GET /api/v1/customer-financials/`

Query parameters: `page` (DRF page number), `search` (customer name/email/phone), `status` (`outstanding` or `paid`), and `ordering` (`name`, `total_invoiced`, `total_received`, `outstanding_amount`, `invoice_count`, or `last_payment_at`; prefix `-` for descending).

Response is a normal DRF page (`count`, `next`, `previous`, `results`) with an additional `overview` object. Each result includes customer contact fields, backend-calculated total invoiced/received/outstanding, invoice/unpaid/partial/paid counts, last successful payment timestamp, and financial status. `overview` contains portfolio totals and outstanding/partial/paid counts for the current search/filter scope.

Errors: `401` unauthenticated, `403` authenticated user without a merchant profile.

## `GET /api/v1/customers/<uuid>/`

Existing endpoint, expanded response. In addition to customer/profile and existing financial fields it now returns invoice history with issue/create dates and individual canonical balance/payment state; payment history with transaction status, method, invoice and optional refund details; overdue balance from invoices with due dates; and successful payment transaction count. Pending/failed payments are returned for history but excluded from received sums.

Errors: `401` unauthenticated, `404` customer is missing or belongs to another merchant.

## `POST /api/v1/invoices/`

Existing endpoint, expanded `save_as_draft: true` creates a draft; otherwise the server issues it. The existing client-controlled `status` field remains ignored, and normal creation remains issued by default. The existing `items[]` supports multiple lines with `name`, `description`, `quantity`, and `unit_price`. Tax, discount and total calculations remain server-side through the existing invoice service.

Example:

```json
{
  "customer": "<merchant-owned-customer-uuid>",
  "save_as_draft": true,
  "tax_amount": "10.00",
  "discount_amount": "5.00",
  "items": [
    {"name": "Service", "quantity": "2", "unit_price": "100.00"},
    {"name": "Parts", "quantity": "1", "unit_price": "25.00"}
  ]
}
```

Errors: DRF field validation or `400 {"detail": ...}` for service business validation. Foreign-merchant customer IDs are rejected by the existing invoice service.

## `POST /api/v1/invoices/<uuid>/collect/`

Records a payment already received by the merchant against one invoice. It does not initiate a payment-provider charge.

Request:

```json
{
  "amount": "25.00",
  "payment_method": "CASH",
  "idempotency_key": "<unique-key-for-this-collection-attempt>"
}
```

`payment_method` accepts `CASH`, `UPI`, `CARD`, `BANK`, or `OTHER`. The invoice is locked and its current canonical balance is checked inside the transaction. An amount above current outstanding returns `400`; repeated identical requests with the same key return the existing payment transaction; conflicting reuse is rejected. When the final outstanding amount is collected, the existing invoice lifecycle service marks the invoice paid. Draft/cancelled invoices and invoices belonging to another merchant cannot be collected against.

Success: `201` with the existing `PaymentTransactionSerializer` response. Errors: `400` invalid payload/business rule, `401` unauthenticated, `404` invoice missing or outside merchant scope.

## Compatibility note

No database fields or migrations were added. PostgreSQL transaction and row-lock behavior must be verified with the isolated test database before relying on concurrent collection safety in the local PostgreSQL environment.
