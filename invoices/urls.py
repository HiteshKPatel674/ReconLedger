from django.urls import path
from .views import (
    InvoiceListCreateView, InvoiceDetailView, 
    InvoiceIssueView, InvoiceCancelView,
    CustomerInvoiceListView
)

urlpatterns = [
    path('invoices/', InvoiceListCreateView.as_view(), name='invoice_list_create'),
    path('invoices/<uuid:pk>/', InvoiceDetailView.as_view(), name='invoice_detail'),
    path('invoices/<uuid:pk>/issue/', InvoiceIssueView.as_view(), name='invoice_issue'),
    path('invoices/<uuid:pk>/cancel/', InvoiceCancelView.as_view(), name='invoice_cancel'),
    
    # Adding customer invoices route here instead of customers app to keep invoice routing central
    path('customers/<uuid:customer_id>/invoices/', CustomerInvoiceListView.as_view(), name='customer_invoices'),
]
