"""Canonical Decimal-based invoice and customer balance calculations."""
from decimal import Decimal

from django.db.models import Q

from invoices.models import Invoice, InvoiceStatus
from payments.models import (
    PaymentTransaction,
    PaymentTransactionStatus,
    Refund,
    RefundStatus,
)


ZERO = Decimal("0.00")
CAPTURED_STATUSES = (
    PaymentTransactionStatus.SUCCESS,
    PaymentTransactionStatus.REFUNDED,
)
PENDING_REFUND_STATUSES = (RefundStatus.PENDING, RefundStatus.PROCESSING)


def _empty_invoice_balance(invoice):
    return {
        "invoice": invoice,
        "gross_received": ZERO,
        "applied_amount": ZERO,
        "unapplied_amount": ZERO,
        "successful_refunds": ZERO,
        "refunded_from_applied": ZERO,
        "net_applied": ZERO,
        "outstanding": max(ZERO, invoice.total_amount),
        "overpayment": ZERO,
        "pending_refund_due": ZERO,
    }


def calculate_invoice_balances(invoices):
    """Return one canonical balance dictionary per invoice using a batched query.

    Refunds are attributed to unapplied money first. Any successful refund amount
    beyond that payment's unapplied remainder reduces its applied balance, up to
    the amount previously applied to that payment.
    """
    invoice_list = list(invoices)
    balances = {invoice.pk: _empty_invoice_balance(invoice) for invoice in invoice_list}
    if not balances:
        return balances

    invoice_merchant_ids = {invoice.merchant_id for invoice in invoice_list}
    invoice_by_id = {invoice.pk: invoice for invoice in invoice_list}
    payments = PaymentTransaction.objects.filter(
        invoice_id__in=balances,
        merchant_id__in=invoice_merchant_ids,
        status__in=CAPTURED_STATUSES,
    ).select_related("refund_obligation")

    for payment in payments:
        invoice = invoice_by_id[payment.invoice_id]
        if payment.merchant_id != invoice.merchant_id:
            continue
        balance = balances[payment.invoice_id]
        amount = payment.amount or ZERO
        applied = payment.applied_amount or ZERO
        unapplied = max(ZERO, amount - applied)

        balance["gross_received"] += amount
        balance["applied_amount"] += applied
        balance["unapplied_amount"] += unapplied

        try:
            refund = payment.refund_obligation
        except Refund.DoesNotExist:
            continue

        if refund.status == RefundStatus.REFUNDED:
            balance["successful_refunds"] += refund.amount
            balance["refunded_from_applied"] += min(
                applied,
                max(ZERO, refund.amount - unapplied),
            )
        elif refund.status in PENDING_REFUND_STATUSES:
            balance["pending_refund_due"] += refund.amount

    for balance in balances.values():
        invoice = balance["invoice"]
        balance["net_applied"] = max(
            ZERO,
            balance["applied_amount"] - balance["refunded_from_applied"],
        )
        balance["outstanding"] = max(
            ZERO,
            invoice.total_amount - balance["net_applied"],
        )
        balance["overpayment"] = max(
            ZERO,
            balance["gross_received"]
            - balance["successful_refunds"]
            - invoice.total_amount,
        )
    return balances


def calculate_invoice_balance(invoice):
    return calculate_invoice_balances([invoice])[invoice.pk]


def get_amount_to_apply(invoice, payment_amount):
    """Cap a successful receipt at the invoice's current net outstanding."""
    return min(payment_amount, calculate_invoice_balance(invoice)["outstanding"])


def calculate_payment_refund_balance(payment):
    """Return refund totals for one payment, applying excess-first attribution."""
    try:
        refund = payment.refund_obligation
    except Refund.DoesNotExist:
        return {"successful_refunds": ZERO, "refunded_from_applied": ZERO, "pending_refund_due": ZERO}

    result = {"successful_refunds": ZERO, "refunded_from_applied": ZERO, "pending_refund_due": ZERO}
    if refund.status == RefundStatus.REFUNDED:
        if payment.invoice_id is None:
            result["successful_refunds"] = refund.amount
            return result
        applied = payment.applied_amount or ZERO
        unapplied = max(ZERO, (payment.amount or ZERO) - applied)
        result["successful_refunds"] = refund.amount
        result["refunded_from_applied"] = min(applied, max(ZERO, refund.amount - unapplied))
    elif refund.status in PENDING_REFUND_STATUSES:
        result["pending_refund_due"] = refund.amount
    return result


def calculate_customer_financials_bulk(customers):
    """Calculate customer summaries with one invoice and one payment query."""
    customer_list = list(customers)
    customer_ids = [customer.pk for customer in customer_list]
    results = {
        customer.pk: {
            "total_invoiced": ZERO,
            "total_received": ZERO,
            "total_applied": ZERO,
            "unapplied_amount": ZERO,
            "successful_refunds": ZERO,
            "refunded_from_applied": ZERO,
            "net_applied": ZERO,
            "refund_due": ZERO,
            "outstanding_amount": ZERO,
            "overpayment_amount": ZERO,
            "payment_status": "NO PENDING",
        }
        for customer in customer_list
    }
    if not customer_ids:
        return results

    customer_merchant_ids = {customer.pk: customer.merchant_id for customer in customer_list}
    invoices = [invoice for invoice in Invoice.objects.filter(customer_id__in=customer_ids)
                if customer_merchant_ids.get(invoice.customer_id) == invoice.merchant_id]
    invoice_balances = calculate_invoice_balances(invoices)
    billable_invoice_ids = {
        invoice.pk for invoice in invoices
        if invoice.status not in (InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED)
    }
    for invoice in invoices:
        if invoice.status in (InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED):
            continue
        result = results[invoice.customer_id]
        balance = invoice_balances[invoice.pk]
        result["total_invoiced"] += invoice.total_amount
        result["total_applied"] += balance["applied_amount"]
        result["unapplied_amount"] += balance["unapplied_amount"]
        result["successful_refunds"] += balance["successful_refunds"]
        result["refunded_from_applied"] += balance["refunded_from_applied"]
        result["net_applied"] += balance["net_applied"]
        result["refund_due"] += balance["pending_refund_due"]
        result["outstanding_amount"] += balance["outstanding"]
        result["overpayment_amount"] += balance["overpayment"]

    payments = PaymentTransaction.objects.filter(
        Q(customer_id__in=customer_ids) | Q(invoice__customer_id__in=customer_ids),
        merchant_id__in=set(customer_merchant_ids.values()),
        status__in=CAPTURED_STATUSES,
    ).select_related("invoice", "refund_obligation")
    for payment in payments:
        # Invoice ownership is authoritative when a transaction is linked.
        customer_id = payment.invoice.customer_id if payment.invoice_id else payment.customer_id
        if customer_merchant_ids.get(customer_id) != payment.merchant_id:
            continue
        if payment.invoice_id and payment.invoice.merchant_id != payment.merchant_id:
            continue
        if customer_id in results:
            result = results[customer_id]
            result["total_received"] += payment.amount
            if not payment.invoice_id:
                # An unlinked receipt is unmatched funds by definition. A
                # legacy applied_amount value cannot allocate it to an invoice.
                result["unapplied_amount"] += payment.amount
                refund_balance = calculate_payment_refund_balance(payment)
                result["successful_refunds"] += refund_balance["successful_refunds"]
                result["refunded_from_applied"] += refund_balance["refunded_from_applied"]
                result["refund_due"] += refund_balance["pending_refund_due"]
            elif payment.invoice_id not in billable_invoice_ids:
                # Draft/cancelled invoices are not portfolio receivables. Keep
                # their captured payment visible as unapplied portfolio funds.
                result["unapplied_amount"] += payment.amount
                refund_balance = calculate_payment_refund_balance(payment)
                result["successful_refunds"] += refund_balance["successful_refunds"]
                result["refund_due"] += refund_balance["pending_refund_due"]

    for result in results.values():
        if result["outstanding_amount"] > ZERO:
            result["payment_status"] = "PAYMENT PENDING"
    return results


def calculate_customer_financials(customer):
    return calculate_customer_financials_bulk([customer])[customer.pk]


def calculate_merchant_financials(merchant, invoices=None):
    """Return merchant totals, keeping unmatched receipts separate from invoices."""
    invoice_list = list(invoices) if invoices is not None else list(
        Invoice.objects.filter(merchant=merchant)
    )
    balances = calculate_invoice_balances(invoice_list)
    invoice_ids = set(balances)
    billable_invoice_ids = {
        invoice.pk for invoice in invoice_list
        if invoice.status not in (InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED)
    }
    result = {
        "gross_received": ZERO,
        "applied_amount": ZERO,
        "unapplied_amount": ZERO,
        "successful_refunds": ZERO,
        "refunded_from_applied": ZERO,
        "net_applied": ZERO,
        "outstanding": ZERO,
        "overpayment": ZERO,
        "pending_refund_due": ZERO,
        "unmatched_received": ZERO,
    }
    for invoice in invoice_list:
        if invoice.pk not in billable_invoice_ids:
            continue
        balance = balances[invoice.pk]
        for key in (
            "applied_amount", "unapplied_amount", "successful_refunds",
            "refunded_from_applied", "net_applied", "overpayment", "pending_refund_due",
        ):
            result[key] += balance[key]
        if invoice.status not in (InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED):
            result["outstanding"] += balance["outstanding"]

    payments = PaymentTransaction.objects.filter(
        merchant=merchant,
        status__in=CAPTURED_STATUSES,
    ).select_related("invoice", "refund_obligation")
    for payment in payments:
        result["gross_received"] += payment.amount
        if payment.invoice_id in billable_invoice_ids:
            continue
        if payment.invoice_id not in invoice_ids:
            result["unmatched_received"] += payment.amount
        result["unapplied_amount"] += payment.amount
        refund_balance = calculate_payment_refund_balance(payment)
        result["successful_refunds"] += refund_balance["successful_refunds"]
        result["pending_refund_due"] += refund_balance["pending_refund_due"]
    return result


def apply_payment_to_invoice(payment, invoice):
    """Apply a successful payment to one invoice, locking rows in a stable order.

    The caller must run inside an atomic transaction. The invoice lock serializes
    competing applications on databases that implement row-level locking.
    """
    invoice = Invoice.objects.select_for_update().get(pk=invoice.pk)
    payment = PaymentTransaction.objects.select_for_update().get(pk=payment.pk)

    if invoice.merchant_id != payment.merchant_id:
        raise ValueError("Payment and invoice must belong to the same merchant")
    if payment.currency != invoice.currency:
        raise ValueError("Payment and invoice currencies must match")
    if payment.customer_id and payment.customer.merchant_id != payment.merchant_id:
        raise ValueError("Payment customer must belong to the payment merchant")
    if invoice.customer_id and invoice.customer.merchant_id != invoice.merchant_id:
        raise ValueError("Invoice customer must belong to the invoice merchant")
    if payment.customer_id and invoice.customer_id and payment.customer_id != invoice.customer_id:
        raise ValueError("Payment customer must match the invoice customer")
    if payment.amount <= ZERO or payment.applied_amount < ZERO or payment.applied_amount > payment.amount:
        raise ValueError("Payment amount and application are outside allowed bounds")
    if invoice.status in (InvoiceStatus.DRAFT, InvoiceStatus.CANCELLED):
        raise ValueError("Cannot apply a payment to a draft or cancelled invoice")
    if payment.status != PaymentTransactionStatus.SUCCESS:
        raise ValueError("Only successful payments can be applied to an invoice")
    if payment.invoice_id and payment.invoice_id != invoice.pk:
        raise ValueError("Payment is already linked to a different invoice")
    if payment.invoice_id == invoice.pk and payment.applied_amount > ZERO:
        return payment
    if payment.applied_amount > ZERO and not payment.invoice_id:
        raise ValueError("Payment already has an application but no invoice link")

    payment.invoice = invoice
    payment.applied_amount = get_amount_to_apply(invoice, payment.amount)
    payment.save(update_fields=["invoice", "applied_amount", "updated_at"])
    return payment


def ensure_overpayment_refund(payment, invoice, reason):
    if payment.merchant_id != invoice.merchant_id:
        raise ValueError("Payment and invoice must belong to the same merchant")
    if payment.currency != invoice.currency:
        raise ValueError("Payment and invoice currencies must match")
    excess = max(ZERO, payment.amount - payment.applied_amount)
    if excess == ZERO:
        return None
    refund, _ = Refund.objects.get_or_create(
        original_payment=payment,
        defaults={
            "merchant": payment.merchant,
            "customer": payment.customer or invoice.customer,
            "invoice": invoice,
            "amount": excess,
            "status": RefundStatus.PENDING,
            "reason": reason,
        },
    )
    return refund
