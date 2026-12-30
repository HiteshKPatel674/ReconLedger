from django.urls import path
from .views import MerchantProfileView, CustomerListCreateView, CustomerDetailView, CustomerFinancialsView

urlpatterns = [
    path('merchant/', MerchantProfileView.as_view(), name='merchant_profile'),
    path('customers/', CustomerListCreateView.as_view(), name='customer_list_create'),
    path('customer-financials/', CustomerFinancialsView.as_view(), name='customer_financials'),
    path('customers/<uuid:pk>/', CustomerDetailView.as_view(), name='customer_detail'),
]
