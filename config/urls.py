"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.0/topics/http/urls/
"""
from django.contrib import admin
from django.urls import path, include
from common.views import HealthCheckView, ReadinessCheckView

urlpatterns = [
    path('admin/', admin.site.urls),
    path('api/v1/health/', HealthCheckView.as_view(), name='health_check'),
    path('api/v1/ready/', ReadinessCheckView.as_view(), name='readiness_check'),
    path('api/v1/auth/', include('authentication.urls')),
    path('api/v1/', include('customers.urls')),
    path('api/v1/', include('invoices.urls')),
    path('api/v1/', include('payments.urls')),
    path('api/v1/', include('reconciliation.urls')),
    path('api/v1/bills/', include('bills.urls')),
    path('api/v1/dashboard/', include('dashboard.urls')),
    path('api/v1/notifications/', include('notifications.urls')),
    path('api/v1/reports/', include('reports.urls')),
    path('api/v1/voice/', include('voice.urls')),
]
