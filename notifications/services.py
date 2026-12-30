from notifications.models import Notification, NotificationType
from django.db import transaction

def create_notification(merchant, notification_type, title, message, 
                        related_invoice=None, related_customer=None, 
                        related_reconciliation=None, idempotency_key=None):
    """
    Creates a notification for a merchant.
    If idempotency_key is provided, ensures a notification with the same type and key 
    does not already exist for this merchant.
    """
    if idempotency_key:
        with transaction.atomic():
            exists = Notification.objects.filter(
                merchant=merchant,
                notification_type=notification_type,
                idempotency_key=idempotency_key
            ).exists()
            if exists:
                return None
                
            return Notification.objects.create(
                merchant=merchant,
                notification_type=notification_type,
                title=title,
                message=message,
                related_invoice=related_invoice,
                related_customer=related_customer,
                related_reconciliation=related_reconciliation,
                idempotency_key=idempotency_key
            )
    else:
        return Notification.objects.create(
            merchant=merchant,
            notification_type=notification_type,
            title=title,
            message=message,
            related_invoice=related_invoice,
            related_customer=related_customer,
            related_reconciliation=related_reconciliation
        )

def check_and_create_customer_pending_notification(customer):
    """
    Check if the customer has a pending amount and if they do not already have an UNREAD 
    CUSTOMER_PAYMENT_PENDING notification, create one.
    This prevents spamming the user when multiple partial payments occur.
    """
    from payments.balances import calculate_customer_financials
    from decimal import Decimal

    pending_amount = calculate_customer_financials(customer)['outstanding_amount']
    
    if pending_amount > Decimal('0.00'):
        # Avoid creating duplicate if there's already an unread one
        has_unread = Notification.objects.filter(
            merchant=customer.merchant,
            notification_type=NotificationType.CUSTOMER_PAYMENT_PENDING,
            related_customer=customer,
            is_read=False
        ).exists()
        
        if not has_unread:
            # We can use an idempotency key combining the current pending amount
            # so we only notify once per distinct pending amount if needed, 
            # or just rely on the is_read check. Using is_read check is cleaner for the UX.
            title = "Customer Payment Pending"
            message = f"{customer.name} has ₹{pending_amount:,.2f} in pending payments."
            create_notification(
                merchant=customer.merchant,
                notification_type=NotificationType.CUSTOMER_PAYMENT_PENDING,
                title=title,
                message=message,
                related_customer=customer
            )
