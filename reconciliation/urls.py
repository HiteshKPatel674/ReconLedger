from django.urls import path
from .views import (
    ReconciliationRecordListView, ReconciliationRecordDetailView,
    RunReconciliationView, ReconciliationSummaryView,
    UnmatchedPaymentsView, UnpaidInvoicesView,
    ConfirmMatchView, RejectMatchView, ReconciliationAuditLogListView,
    ReconciliationHistoryListView
)

urlpatterns = [
    path('reconciliation/', ReconciliationRecordListView.as_view(), name='reconciliation_list'),
    path('reconciliation/history/', ReconciliationHistoryListView.as_view(), name='reconciliation_history'),
    path('reconciliation/summary/', ReconciliationSummaryView.as_view(), name='reconciliation_summary'),
    path('reconciliation/run/', RunReconciliationView.as_view(), name='reconciliation_run'),
    path('reconciliation/unmatched-payments/', UnmatchedPaymentsView.as_view(), name='reconciliation_unmatched'),
    path('reconciliation/unpaid-invoices/', UnpaidInvoicesView.as_view(), name='reconciliation_unpaid'),
    path('reconciliation/<uuid:pk>/', ReconciliationRecordDetailView.as_view(), name='reconciliation_detail'),
    path('reconciliation/<uuid:pk>/confirm/', ConfirmMatchView.as_view(), name='reconciliation_confirm'),
    path('reconciliation/<uuid:pk>/reject/', RejectMatchView.as_view(), name='reconciliation_reject'),
    path('reconciliation/<uuid:pk>/audit-logs/', ReconciliationAuditLogListView.as_view(), name='reconciliation_audit_logs'),
]
