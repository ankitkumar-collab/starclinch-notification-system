from django.core.exceptions import ValidationError
from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APITestCase

from triggers.models import Trigger


class TriggerModelTests(TestCase):
    def test_trigger_stores_key_and_timestamps(self):
        trigger = Trigger.objects.create(key="login", name="Login")

        self.assertEqual(trigger.key, "login")
        self.assertIsNotNone(trigger.created_at)
        self.assertIsNotNone(trigger.updated_at)

    def test_trigger_key_must_be_unique(self):
        Trigger.objects.create(key="login", name="Login")

        with self.assertRaises(ValidationError):
            Trigger.objects.create(key="login", name="Another login")

    def test_trigger_key_must_be_a_lowercase_event_identifier(self):
        for invalid_key in ("Login", "login-event", "1login", "login event"):
            with self.subTest(key=invalid_key):
                with self.assertRaises(ValidationError):
                    Trigger.objects.create(key=invalid_key, name="Invalid key")


class TriggerApiTests(APITestCase):
    endpoint = "/api/admin/triggers/"

    def setUp(self):
        user_model = get_user_model()
        self.admin = user_model.objects.create_user(username="trigger-admin", password="test-password", is_staff=True)
        self.regular_user = user_model.objects.create_user(username="trigger-user", password="test-password")
        self.login_trigger = Trigger.objects.create(key="login", name="Login", description="Website sign in")

    def authenticate_admin(self):
        self.client.force_authenticate(user=self.admin)

    def test_staff_can_list_retrieve_create_and_update_triggers(self):
        self.authenticate_admin()
        expected_fields = {"id", "key", "name", "description", "is_active", "created_at", "updated_at"}

        list_response = self.client.get(self.endpoint)
        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(len(list_response.data), 1)
        self.assertEqual(list_response.data[0]["key"], "login")
        self.assertEqual(set(list_response.data[0]), expected_fields)

        retrieve_response = self.client.get(f"{self.endpoint}{self.login_trigger.pk}/")
        self.assertEqual(retrieve_response.status_code, 200)
        self.assertEqual(retrieve_response.data["name"], "Login")
        self.assertEqual(set(retrieve_response.data), expected_fields)

        create_response = self.client.post(
            self.endpoint,
            {"key": "logout", "name": "Logout", "description": "Website sign out"},
            format="json",
        )
        self.assertEqual(create_response.status_code, 201)
        self.assertEqual(set(create_response.data), expected_fields)

        update_response = self.client.patch(
            f"{self.endpoint}{create_response.data['id']}/",
            {"name": "User logout", "is_active": False},
            format="json",
        )
        self.assertEqual(update_response.status_code, 200)
        self.assertEqual(update_response.data["key"], "logout")
        self.assertEqual(update_response.data["name"], "User logout")
        self.assertFalse(update_response.data["is_active"])
        self.assertEqual(set(update_response.data), expected_fields)

        full_update = self.client.put(
            f"{self.endpoint}{create_response.data['id']}/",
            {
                "key": "logout",
                "name": "Logout",
                "description": "Website sign out",
                "is_active": True,
            },
            format="json",
        )
        self.assertEqual(full_update.status_code, 200)
        self.assertEqual(full_update.data["key"], "logout")
        self.assertEqual(set(full_update.data), expected_fields)

        delete_response = self.client.delete(f"{self.endpoint}{create_response.data['id']}/")
        self.assertEqual(delete_response.status_code, 405)

    def test_duplicate_and_invalid_event_keys_return_validation_errors(self):
        self.authenticate_admin()

        duplicate_response = self.client.post(
            self.endpoint,
            {"key": "login", "name": "Duplicate login"},
            format="json",
        )
        self.assertEqual(duplicate_response.status_code, 400)
        self.assertEqual(duplicate_response.data["error"]["code"], "validation_error")
        self.assertIn("key", duplicate_response.data["error"]["details"])

        for invalid_key in ("Login", "login-event", "1login", "login event"):
            with self.subTest(key=invalid_key):
                response = self.client.post(
                    self.endpoint,
                    {"key": invalid_key, "name": "Invalid key"},
                    format="json",
                )
                self.assertEqual(response.status_code, 400)
                self.assertIn("key", response.data["error"]["details"])

    def test_required_fields_are_validated(self):
        self.authenticate_admin()

        response = self.client.post(self.endpoint, {"key": "logout"}, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["error"]["code"], "validation_error")
        self.assertIn("name", response.data["error"]["details"])

    def test_unauthenticated_and_non_admin_users_cannot_manage_triggers(self):
        unauthenticated = self.client.get(self.endpoint)
        self.assertEqual(unauthenticated.status_code, 403)
        self.assertEqual(unauthenticated.data["error"]["code"], "not_authenticated")

        self.client.force_authenticate(user=self.regular_user)
        responses = [
            self.client.get(self.endpoint),
            self.client.post(self.endpoint, {"key": "logout", "name": "Logout"}, format="json"),
            self.client.get(f"{self.endpoint}{self.login_trigger.pk}/"),
            self.client.patch(f"{self.endpoint}{self.login_trigger.pk}/", {"is_active": False}, format="json"),
        ]
        for response in responses:
            self.assertEqual(response.status_code, 403)
            self.assertEqual(response.data["error"]["code"], "permission_denied")

    def test_update_rejects_duplicate_key(self):
        self.authenticate_admin()
        logout = Trigger.objects.create(key="logout", name="Logout")

        response = self.client.patch(
            f"{self.endpoint}{logout.pk}/",
            {"key": "login"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("key", response.data["error"]["details"])
