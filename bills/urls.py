from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import HandwrittenBillViewSet

router = DefaultRouter()
router.register(r'', HandwrittenBillViewSet, basename='bill')

urlpatterns = [
    path('', include(router.urls)),
]
