from typing import Optional
from .models import Merchant, Customer
from django.core.exceptions import ObjectDoesNotExist

def get_merchant_for_user(user, auto_create: bool = True) -> Optional[Merchant]:
    if not user or not user.is_authenticated:
        return None
    try:
        return user.merchant_profile
    except ObjectDoesNotExist:
        if not auto_create:
            return None
        # Auto-create merchant profile if user exists without one
        business_name = f"{user.first_name} {user.last_name}".strip() or (user.email.split('@')[0] if user.email else "Merchant")
        merchant, _ = Merchant.objects.get_or_create(
            owner=user,
            defaults={
                'business_name': business_name or 'Merchant Business',
                'email': user.email or '',
                'phone_number': user.phone_number or ''
            }
        )
        return merchant

def create_merchant_for_user(user, business_name: str, phone_number: str, email: str, **kwargs) -> Merchant:
    if get_merchant_for_user(user):
        raise ValueError("User already has a merchant profile")
    
    merchant = Merchant.objects.create(
        owner=user,
        business_name=business_name,
        phone_number=phone_number,
        email=email,
        **kwargs
    )
    return merchant

def get_customers_for_merchant(merchant: Merchant):
    return Customer.objects.filter(merchant=merchant)

def create_customer_for_merchant(merchant: Merchant, name: str, **kwargs) -> Customer:
    return Customer.objects.create(
        merchant=merchant,
        name=name,
        **kwargs
    )
