from django.urls import path
from .views import (
    PaymentRequestListCreateView, PaymentRequestDetailView,
    PaymentRequestCancelView, PaymentRequestQRView,
    PaymentRequestConfirmCashView,
    MockSimulateSuccessView,
    PaymentTransactionListView, PaymentTransactionDetailView, PaymentTransactionSummaryView,
    DevelopmentPaymentSimulateView,
    BankStatementImportView,
    BankStatementImportJobDetailView,
    RefundListView, RefundDetailView, RefundProcessView
    , InvoiceCollectionView
)

urlpatterns = [
    path('invoices/<uuid:pk>/collect/', InvoiceCollectionView.as_view(), name='invoice_collect_payment'),
    path('payment-requests/', PaymentRequestListCreateView.as_view(), name='payment_request_list_create'),
    path('payment-requests/<uuid:pk>/', PaymentRequestDetailView.as_view(), name='payment_request_detail'),
    path('payment-requests/<uuid:pk>/cancel/', PaymentRequestCancelView.as_view(), name='payment_request_cancel'),
    path('payment-requests/<uuid:pk>/confirm-cash/', PaymentRequestConfirmCashView.as_view(), name='payment_request_confirm_cash'),
    path('payment-requests/<uuid:pk>/qr/', PaymentRequestQRView.as_view(), name='payment_request_qr'),
    path('payment-requests/<uuid:pk>/simulate-success/', MockSimulateSuccessView.as_view(), name='payment_request_simulate_success'),
    
    path('payments/', PaymentTransactionListView.as_view(), name='payment_transaction_list'),
    path('payments/summary/', PaymentTransactionSummaryView.as_view(), name='payment_transaction_summary'),
    path('payments/<uuid:pk>/', PaymentTransactionDetailView.as_view(), name='payment_transaction_detail'),
    
    # Import Statement Route
    path('payments/import-statement/', BankStatementImportView.as_view(), name='payment_statement_import'),
    path('payments/import-jobs/<uuid:pk>/', BankStatementImportJobDetailView.as_view(), name='import-job-detail'),
    
    # Development Payment Simulator Route
    path('simulate/', DevelopmentPaymentSimulateView.as_view(), name='payment_simulate'),
    
    # Refunds
    path('refunds/', RefundListView.as_view(), name='refund_list'),
    path('refunds/<uuid:pk>/', RefundDetailView.as_view(), name='refund_detail'),
    path('refunds/<uuid:pk>/process/', RefundProcessView.as_view(), name='refund_process'),
]
