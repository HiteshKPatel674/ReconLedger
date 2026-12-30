from django.urls import path
from . import views

urlpatterns = [
    path('summary/', views.ReportSummaryView.as_view(), name='report-summary'),
    path('payments/trend/', views.PaymentTrendView.as_view(), name='report-payment-trend'),
    path('customers/top/', views.TopCustomersView.as_view(), name='report-top-customers'),
    path('overdue/', views.OverdueInvoicesView.as_view(), name='report-overdue'),
    path('export/', views.ExportReportView.as_view(), name='report-export'),
]
