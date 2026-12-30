from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIClient

from customers.models import Merchant


class HealthAndReadinessTests(TestCase):
    def setUp(self):
        self.client = APIClient()

    def test_health_endpoint_returns_ok_without_auth(self):
        res = self.client.get(reverse("health_check"))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data, {"status": "ok"})

    def test_ready_endpoint_returns_ready_when_database_reachable(self):
        res = self.client.get(reverse("readiness_check"))
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data, {"status": "ready", "database": "ok"})

    def test_ready_endpoint_returns_503_without_leaking_exception_text(self):
        with patch("common.views.connection.cursor", side_effect=RuntimeError("secret db host")):
            res = self.client.get(reverse("readiness_check"))
        self.assertEqual(res.status_code, 503)
        self.assertEqual(res.data, {"status": "unavailable", "database": "error"})
        self.assertNotIn("secret db host", str(res.data))


class AtomicRegistrationTests(TestCase):
    def test_registration_rolls_back_user_if_merchant_creation_fails(self):
        user_model = get_user_model()
        client = APIClient()
        with patch(
            "authentication.serializers.Merchant.objects.get_or_create",
            side_effect=RuntimeError("merchant creation failed"),
        ):
            with self.assertRaises(RuntimeError):
                client.post(
                    reverse("auth_register"),
                    {
                        "email": "atomic-fail@example.test",
                        "password": "StrongPassword!123",
                        "password_confirm": "StrongPassword!123",
                        "first_name": "Atomic",
                        "last_name": "User",
                    },
                    format="json",
                )
        self.assertFalse(user_model.objects.filter(email="atomic-fail@example.test").exists())
        self.assertFalse(Merchant.objects.filter(email="atomic-fail@example.test").exists())
