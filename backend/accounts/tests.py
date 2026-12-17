from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APIClient, APITestCase

from notifications.models import NotificationChannel, NotificationTemplate
from notifications.providers import NotConfiguredProvider
from triggers.models import Trigger


class SessionAuthenticationTests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="website-user",
            password="correct-horse-battery-staple",
            first_name="Website",
        )
        self.client = APIClient(enforce_csrf_checks=True)

    def csrf_token(self):
        response = self.client.get(reverse("auth-csrf"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ready"})
        self.assertNotIn("csrf", response.json())
        return self.client.cookies["csrftoken"].value

    def login(self, username="website-user", password="correct-horse-battery-staple"):
        csrf_token = self.csrf_token()
        return self.client.post(
            reverse("auth-login"),
            {"username": username, "password": password},
            format="json",
            HTTP_X_CSRFTOKEN=csrf_token,
        )

    def test_valid_login_uses_session_cookie_and_safe_profile_response(self):
        response = self.login()

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["user"]["username"], "website-user")
        self.assertTrue(response.cookies["sessionid"]["httponly"])
        self.assertNotIn("password", response.data)
        self.assertNotIn("token", response.data)
        self.assertNotIn("secret", response.data)
        self.assertEqual(response["Cache-Control"], "no-store")

    def test_invalid_login_uses_generic_error_and_does_not_authenticate(self):
        response = self.login(username="unknown-user", password="wrong-password")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["error"]["code"], "invalid_credentials")
        self.assertEqual(response.data["error"]["message"], "Invalid username or password.")
        self.assertNotIn("unknown-user", str(response.data))
        self.assertNotIn("wrong-password", str(response.data))

    def test_login_rejects_missing_csrf_cookie_header(self):
        response = self.client.post(
            reverse("auth-login"),
            {"username": "website-user", "password": "correct-horse-battery-staple"},
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["error"]["code"], "csrf_failed")

    def test_current_user_requires_authentication_and_returns_safe_profile(self):
        anonymous_response = self.client.get(reverse("auth-current-user"))
        self.assertEqual(anonymous_response.status_code, 403)
        self.assertEqual(anonymous_response.data["error"]["code"], "not_authenticated")

        login_response = self.login()
        self.assertEqual(login_response.status_code, 200)
        profile_response = self.client.get(reverse("auth-current-user"))

        self.assertEqual(profile_response.status_code, 200)
        self.assertEqual(profile_response.data["user"]["id"], self.user.id)
        self.assertNotIn("password", profile_response.data["user"])
        self.assertNotIn("token", profile_response.data["user"])

    def test_logout_requires_csrf_and_invalidates_session(self):
        self.assertEqual(self.login().status_code, 200)
        csrf_token = self.client.cookies["csrftoken"].value
        response = self.client.post(reverse("auth-logout"), {}, format="json", HTTP_X_CSRFTOKEN=csrf_token)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {"status": "logged_out"})
        self.assertEqual(self.client.get(reverse("auth-current-user")).status_code, 403)


class AdminApiPermissionTests(APITestCase):
    def setUp(self):
        user_model = get_user_model()
        self.regular_user = user_model.objects.create_user(username="regular", password="test-password")
        self.admin_user = user_model.objects.create_user(
            username="staff-admin",
            password="test-password",
            is_staff=True,
        )
        self.trigger = Trigger.objects.create(key="login", name="Login")
        self.template = NotificationTemplate.objects.create(
            trigger=self.trigger,
            channel=NotificationChannel.WHATSAPP,
            whatsapp_template={
                "name": "login_welcome",
                "language": "en_US",
                "category": "UTILITY",
                "status": "APPROVED",
                "components": [{"type": "BODY", "text": "Welcome"}],
            },
        )

    def test_unauthenticated_user_cannot_access_admin_api(self):
        response = self.client.get("/api/admin/triggers/")

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data["error"]["code"], "not_authenticated")

    def test_non_admin_cannot_read_or_write_admin_resources(self):
        self.client.force_authenticate(user=self.regular_user)

        list_response = self.client.get("/api/admin/triggers/")
        create_response = self.client.post(
            "/api/admin/triggers/",
            {"key": "logout", "name": "Logout"},
            format="json",
        )
        update_response = self.client.patch(
            f"/api/admin/templates/{self.template.pk}/",
            {"is_enabled": False},
            format="json",
        )
        test_send_response = self.client.post(
            f"/api/admin/templates/{self.template.pk}/test-send/",
            {},
            format="json",
        )

        for response in (list_response, create_response, update_response, test_send_response):
            self.assertEqual(response.status_code, 403)
            self.assertEqual(response.data["error"]["code"], "permission_denied")

    def test_session_authenticated_admin_write_requires_csrf(self):
        client = APIClient(enforce_csrf_checks=True)
        client.get("/api/auth/csrf/")
        csrf_token = client.cookies["csrftoken"].value
        login_response = client.post(
            "/api/auth/login/",
            {"username": "staff-admin", "password": "test-password"},
            format="json",
            HTTP_X_CSRFTOKEN=csrf_token,
        )
        self.assertEqual(login_response.status_code, 200)

        response = client.patch(
            f"/api/admin/templates/{self.template.pk}/",
            {"is_enabled": False},
            format="json",
        )

        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.data["error"]["code"], "permission_denied")

    @patch("notifications.views.get_provider_service", return_value=NotConfiguredProvider())
    def test_admin_can_manage_resources_but_test_send_is_not_faked(self, get_provider):
        self.client.force_authenticate(user=self.admin_user)

        create_response = self.client.post(
            "/api/admin/triggers/",
            {"key": "logout", "name": "Logout"},
            format="json",
        )
        self.assertEqual(create_response.status_code, 201)

        test_send_response = self.client.post(
            f"/api/admin/templates/{self.template.pk}/test-send/",
            {"phone": "+15551234567"},
            format="json",
        )
        self.assertEqual(test_send_response.status_code, 503)
        self.assertEqual(test_send_response.data["error"]["code"], "provider_not_configured")
        self.assertIn("No message was sent", test_send_response.data["error"]["message"])
