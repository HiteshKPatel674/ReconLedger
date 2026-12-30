from django.db.models.signals import post_save
from django.dispatch import receiver
from payments.models import PaymentTransaction, PaymentTransactionStatus
from notifications.models import NotificationType
from notifications.services import create_notification

@receiver(post_save, sender=PaymentTransaction)
def payment_transaction_post_save(sender, instance, created, **kwargs):
    if instance.status == PaymentTransactionStatus.SUCCESS:
        # Check idempotency to avoid duplicates if saved multiple times
        idempotency_key = f"PAY_{instance.id}"
        
        invoice = instance.invoice
        amount_val = float(instance.amount)
        if invoice:
            message = f"Payment of ₹{amount_val:,.2f} received for {invoice.invoice_number}."
        else:
            message = f"Payment of ₹{amount_val:,.2f} received (Unmatched)."

        create_notification(
            merchant=instance.merchant,
            notification_type=NotificationType.PAYMENT_RECEIVED,
            title="Payment Received",
            message=message,
            related_invoice=invoice,
            related_customer=instance.customer,
            idempotency_key=idempotency_key
        )
