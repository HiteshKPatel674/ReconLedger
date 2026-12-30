from django.urls import path
from .views import DashboardSummaryView, ReviewItemsView, ExplanationView

urlpatterns = [
    path('summary/', DashboardSummaryView.as_view(), name='dashboard-summary'),
    path('reconciliation/review-queue/', ReviewItemsView.as_view(), name='dashboard-review-queue'),
    path('reconciliation/<uuid:record_id>/explanation/', ExplanationView.as_view(), name='dashboard-explanation'),
]
