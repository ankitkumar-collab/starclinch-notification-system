from unittest.mock import Mock, patch

from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.test import TestCase
from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from notifications.models import NotificationChannel, NotificationLog, NotificationTemplate
from notifications.providers import ProviderResult
from triggers.models import Trigger


def approved_whatsapp_template(text="Welcome {{1}}", **overrides):
    data = {
        "name": "login_welcome",
        "language": "en_US",
        "category": "UTILITY",
        "status": "APPROVED",
        "id": "meta-template-123",
        "components": [{"type": "BODY", "text": text}],
    }
    data.update(overrides)
    return data


class NotificationTemplateModelTests(TestCase):
    def setUp(self):
        self.trigger = Trigger.objects.create(key="login", name="Login")

    def test_trigger_can_have_one_template_for_each_channel(self):
        templates = [
            NotificationTemplate.objects.create(
                trigger=self.trigger,
                channel=NotificationChannel.WHATSAPP,
                whatsapp_template=approved_whatsapp_template(),
                variable_mappings={"1": "user.first_name"},
            ),
            NotificationTemplate.objects.create(
                trigger=self.trigger,
                channel=NotificationChannel.EMAIL,
                subject="Welcome",
                body="Welcome back",
            ),
            NotificationTemplate.objects.create(
                trigger=self.trigger,
                channel=NotificationChannel.WEB_PUSH,
                title="Welcome",
                body="Welcome back",
            ),
        ]

        self.assertEqual(self.trigger.templates.count(), 3)
        self.assertEqual({template.channel for template in templates}, set(NotificationChannel.values))

    def test_database_enforces_one_template_per_trigger_and_channel(self):
        NotificationTemplate.objects.create(
            trigger=self.trigger,
            channel=NotificationChannel.WHATSAPP,
            whatsapp_template=approved_whatsapp_template(),
            variable_mappings={"1": "user.first_name"},
        )
        duplicate = NotificationTemplate(
            trigger=self.trigger,
            channel=NotificationChannel.WHATSAPP,
            whatsapp_template=approved_whatsapp_template(),
            variable_mappings={"1": "user.first_name"},
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                NotificationTemplate.objects.bulk_create([duplicate])

    def test_database_rejects_unsupported_channels(self):
        invalid = NotificationTemplate(trigger=self.trigger, channel="sms", body="Not supported")

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                NotificationTemplate.objects.bulk_create([invalid])

    def test_variable_mappings_accept_simple_paths_and_reject_expressions(self):
        template = NotificationTemplate(
            trigger=self.trigger,
            channel=NotificationChannel.WHATSAPP,
            whatsapp_template=approved_whatsapp_template("Hello {{1}}"),
            variable_mappings={"1": "user.first_name"},
        )
        template.full_clean()

        template.variable_mappings = {"__import__": "os.system"}
        with self.assertRaises(ValidationError):
            template.full_clean()

    def test_variable_mappings_must_be_a_flat_json_object(self):
        template = NotificationTemplate(
            trigger=self.trigger,
            channel=NotificationChannel.WHATSAPP,
            whatsapp_template=approved_whatsapp_template(),
            variable_mappings=["user.first_name"],
        )

        with self.assertRaises(ValidationError):
            template.full_clean()

    def test_variable_mappings_cannot_reference_secrets(self):
        template = NotificationTemplate(
            trigger=self.trigger,
            channel=NotificationChannel.WHATSAPP,
            whatsapp_template=approved_whatsapp_template(),
            variable_mappings={"1": "user.access_token"},
        )

        with self.assertRaises(ValidationError):
            template.full_clean()

    def test_channel_specific_required_fields_are_validated(self):
        with self.assertRaises(ValidationError):
            NotificationTemplate.objects.create(
                trigger=self.trigger,
                channel=NotificationChannel.EMAIL,
                body="Email body",
            )
        with self.assertRaises(ValidationError):
            NotificationTemplate.objects.create(
                trigger=self.trigger,
                channel=NotificationChannel.WEB_PUSH,
                body="Push body",
            )

    def test_whatsapp_requires_approved_provider_template_structure(self):
        template = NotificationTemplate(
            trigger=self.trigger,
            channel=NotificationChannel.WHATSAPP,
            whatsapp_template=approved_whatsapp_template(status="PENDING"),
        )

        with self.assertRaises(ValidationError):
            template.full_clean()

    def test_variable_mappings_must_match_channel_placeholders(self):
        template = NotificationTemplate(
            trigger=self.trigger,
            channel=NotificationChannel.EMAIL,
            subject="Hello {{first_name}}",
            body="Welcome {{first_name}}",
            variable_mappings={},
        )

        with self.assertRaises(ValidationError):
            template.full_clean()


class NotificationTemplateApiTests(APITestCase):
    endpoint = "/api/admin/templates/"

    def setUp(self):
        user_model = get_user_model()
        self.admin = user_model.objects.create_user(username="template-admin", password="test-password", is_staff=True)
        self.regular_user = user_model.objects.create_user(username="template-user", password="test-password")
        self.trigger = Trigger.objects.create(key="login", name="Login")

    def authenticate_admin(self):
        self.client.force_authenticate(user=self.admin)

    def test_admin_can_create_list_retrieve_and_update_each_channel(self):
        self.authenticate_admin()
        payloads = [
            {
                "trigger": self.trigger.pk,
                "channel": "whatsapp",
                "whatsapp_template": approved_whatsapp_template("Welcome {{1}}"),
                "variable_mappings": {"1": "user.first_name"},
            },
            {
                "trigger": self.trigger.pk,
                "channel": "email",
                "subject": "Welcome {{first_name}}",
                "body": "Hello {{first_name}}",
                "variable_mappings": {"first_name": "user.first_name"},
            },
            {
                "trigger": self.trigger.pk,
                "channel": "web_push",
                "title": "Welcome {{first_name}}",
                "body": "You are signed in.",
                "variable_mappings": {"first_name": "user.first_name"},
            },
        ]
        created = []
        for payload in payloads:
            response = self.client.post(self.endpoint, payload, format="json")
            self.assertEqual(response.status_code, 201, response.data)
            self.assertEqual(response.data["trigger"], self.trigger.pk)
            self.assertTrue(response.data["is_enabled"])
            self.assertIn("whatsapp_template", response.data)
            created.append(response.data)

        list_response = self.client.get(self.endpoint)
        self.assertEqual(list_response.status_code, 200)
        self.assertEqual(len(list_response.data), 3)

        whatsapp_id = created[0]["id"]
        retrieve_response = self.client.get(f"{self.endpoint}{whatsapp_id}/")
        self.assertEqual(retrieve_response.status_code, 200)
        self.assertEqual(retrieve_response.data["whatsapp_template"]["name"], "login_welcome")

        edit_response = self.client.patch(
            f"{self.endpoint}{whatsapp_id}/",
            {
                "whatsapp_template": approved_whatsapp_template("Hello again {{1}}"),
                "is_enabled": False,
            },
            format="json",
        )
        self.assertEqual(edit_response.status_code, 200)
        self.assertEqual(edit_response.data["whatsapp_template"]["components"][0]["text"], "Hello again {{1}}")
        self.assertFalse(edit_response.data["is_enabled"])

        toggle_response = self.client.patch(
            f"{self.endpoint}{whatsapp_id}/",
            {"is_enabled": True},
            format="json",
        )
        self.assertEqual(toggle_response.status_code, 200)
        self.assertTrue(toggle_response.data["is_enabled"])

    def test_channel_specific_validation_returns_consistent_errors(self):
        self.authenticate_admin()
        invalid_payloads = [
            {"trigger": self.trigger.pk, "channel": "sms", "body": "Unsupported"},
            {"trigger": self.trigger.pk, "channel": "email", "body": "Missing subject"},
            {"trigger": self.trigger.pk, "channel": "web_push", "body": "Missing title"},
            {
                "trigger": self.trigger.pk,
                "channel": "whatsapp",
                "whatsapp_template": approved_whatsapp_template(status="PENDING"),
            },
        ]

        for payload in invalid_payloads:
            with self.subTest(channel=payload["channel"]):
                response = self.client.post(self.endpoint, payload, format="json")
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.data["error"]["code"], "validation_error")
                self.assertIn("details", response.data["error"])

    def test_database_and_api_enforce_one_template_per_trigger_channel(self):
        self.authenticate_admin()
        payload = {
            "trigger": self.trigger.pk,
            "channel": "email",
            "subject": "Welcome",
            "body": "Welcome back",
        }
        self.assertEqual(self.client.post(self.endpoint, payload, format="json").status_code, 201)

        duplicate_response = self.client.post(self.endpoint, payload, format="json")

        self.assertEqual(duplicate_response.status_code, 400)
        self.assertEqual(duplicate_response.data["error"]["code"], "validation_error")

    def test_unauthenticated_and_non_admin_users_cannot_manage_or_test_send(self):
        unauthenticated = self.client.get(self.endpoint)
        self.assertEqual(unauthenticated.status_code, 403)
        self.assertEqual(unauthenticated.data["error"]["code"], "not_authenticated")

        self.client.force_authenticate(user=self.regular_user)
        responses = [
            self.client.get(self.endpoint),
            self.client.post(self.endpoint, {"trigger": self.trigger.pk, "channel": "email"}, format="json"),
        ]
        for response in responses:
            self.assertEqual(response.status_code, 403)
            self.assertEqual(response.data["error"]["code"], "permission_denied")

    def test_test_send_is_admin_only_and_does_not_claim_delivery(self):
        self.authenticate_admin()
        template = NotificationTemplate.objects.create(
            trigger=self.trigger,
            channel=NotificationChannel.EMAIL,
            subject="Welcome",
            body="Welcome back",
        )

        response = self.client.post(f"{self.endpoint}{template.pk}/test-send/", {}, format="json")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.data["error"]["code"], "provider_not_configured")
        self.assertIn("No message was sent", response.data["error"]["message"])

    @patch("notifications.views.get_provider_service")
    def test_edited_email_template_is_used_by_the_next_test_send(self, get_provider):
        self.authenticate_admin()
        template = NotificationTemplate.objects.create(
            trigger=self.trigger,
            channel=NotificationChannel.EMAIL,
            subject="Original subject",
            body="Original body",
        )
        edit_response = self.client.patch(
            f"{self.endpoint}{template.pk}/",
            {"subject": "Updated subject", "body": "Updated body"},
            format="json",
        )
        self.assertEqual(edit_response.status_code, 200)

        provider = Mock()
        provider.send.return_value = ProviderResult(
            status=NotificationLog.Status.ACCEPTED,
            provider_status="accepted",
            provider_message_id="email-test-456",
        )
        get_provider.return_value = provider
        test_response = self.client.post(
            f"{self.endpoint}{template.pk}/test-send/",
            {"email": "recipient@example.test"},
            format="json",
        )

        self.assertEqual(test_response.status_code, 202)
        message = provider.send.call_args.kwargs["message"]
        self.assertEqual(message.subject, "Updated subject")
        self.assertEqual(message.body, "Updated body")

    @patch("notifications.views.get_provider_service")
    def test_whatsapp_test_send_uses_configured_provider_and_logs_acceptance(self, get_provider):
        self.authenticate_admin()
        self.admin.first_name = "Test Admin"
        self.admin.save()
        template = NotificationTemplate.objects.create(
            trigger=self.trigger,
            channel=NotificationChannel.WHATSAPP,
            whatsapp_template=approved_whatsapp_template("Welcome {{1}}"),
            variable_mappings={"1": "user.first_name"},
        )
        provider = Mock()
        provider.send.return_value = ProviderResult(
            status=NotificationLog.Status.ACCEPTED,
            provider_status="accepted",
            provider_message_id="wamid.test-123",
        )
        get_provider.return_value = provider

        response = self.client.post(
            f"{self.endpoint}{template.pk}/test-send/",
            {"phone": "+15551234567"},
            format="json",
        )

        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.data["status"], "accepted")
        self.assertIn("Delivery is not confirmed", response.data["message"])
        self.assertNotIn("+15551234567", str(response.data))
        provider.send.assert_called_once()
        message = provider.send.call_args.kwargs["message"]
        self.assertEqual(message.variables, {"1": "Test Admin"})
        log = NotificationLog.objects.get(template=template)
        self.assertEqual(log.status, NotificationLog.Status.ACCEPTED)
        self.assertEqual(log.user, self.admin)

    @patch("notifications.views.get_provider_service")
    def test_whatsapp_test_send_provider_failure_is_safe_and_logged(self, get_provider):
        self.authenticate_admin()
        template = NotificationTemplate.objects.create(
            trigger=self.trigger,
            channel=NotificationChannel.WHATSAPP,
            whatsapp_template=approved_whatsapp_template("Welcome"),
        )
        provider = Mock()
        provider.send.side_effect = RuntimeError("access_token=do-not-return-this")
        get_provider.return_value = provider

        response = self.client.post(
            f"{self.endpoint}{template.pk}/test-send/",
            {"phone": "+15551234567"},
            format="json",
        )

        self.assertEqual(response.status_code, 502)
        self.assertNotIn("do-not-return-this", str(response.data))
        log = NotificationLog.objects.get(template=template)
        self.assertEqual(log.status, NotificationLog.Status.FAILED)
        self.assertEqual(log.error_details["code"], "provider_error")

    @patch("notifications.views.get_provider_service")
    def test_web_push_test_send_targets_admin_and_does_not_claim_delivery(self, get_provider):
        self.authenticate_admin()
        template = NotificationTemplate.objects.create(
            trigger=self.trigger,
            channel=NotificationChannel.WEB_PUSH,
            title="Admin test",
            body="A browser push test",
        )
        provider = Mock()
        provider.send.return_value = ProviderResult(
            status=NotificationLog.Status.ACCEPTED,
            provider_status="accepted",
            provider_message_id="onesignal-test-123",
            provider_response={"http_status": 200, "recipients": 1},
        )
        get_provider.return_value = provider

        response = self.client.post(f"{self.endpoint}{template.pk}/test-send/", {}, format="json")

        self.assertEqual(response.status_code, 202)
        self.assertIn("Delivery is not confirmed", response.data["message"])
        self.assertEqual(provider.send.call_args.kwargs["user"], self.admin)
        self.assertEqual(provider.send.call_args.kwargs["message"].title, "Admin test")
        log = NotificationLog.objects.get(template=template)
        self.assertEqual(log.user, self.admin)
        self.assertEqual(log.provider_message_id, "onesignal-test-123")

    @patch("notifications.views.get_provider_service")
    def test_web_push_test_send_reports_unsubscribed_without_success_claim(self, get_provider):
        self.authenticate_admin()
        template = NotificationTemplate.objects.create(
            trigger=self.trigger,
            channel=NotificationChannel.WEB_PUSH,
            title="Admin test",
            body="A browser push test",
        )
        provider = Mock()
        provider.send.return_value = ProviderResult(
            status=NotificationLog.Status.FAILED,
            provider_status="unsubscribed",
            error_details={"code": "unsubscribed", "message": "No active browser subscription."},
        )
        get_provider.return_value = provider

        response = self.client.post(f"{self.endpoint}{template.pk}/test-send/", {}, format="json")

        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.data["error"]["code"], "unsubscribed")


class NotificationLogModelTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="member", password="local-test-password")
        self.trigger = Trigger.objects.create(key="login", name="Login")
        self.template = NotificationTemplate.objects.create(
            trigger=self.trigger,
            channel=NotificationChannel.EMAIL,
            subject="Welcome",
            body="Welcome back",
        )

    def test_log_relationships_and_sanitized_provider_response(self):
        log = NotificationLog.objects.create(
            trigger=self.trigger,
            template=self.template,
            user=self.user,
            channel=NotificationChannel.EMAIL,
            status=NotificationLog.Status.ACCEPTED,
            provider_status="202",
            provider_response={
                "message_id": "msg-123",
                "access_token": "must-not-persist",
                "to": "member@example.com",
                "detail": "Sent to member@example.com with Bearer secret-value",
            },
        )

        self.assertEqual(log.trigger, self.trigger)
        self.assertEqual(log.template, self.template)
        self.assertEqual(log.user, self.user)
        self.assertEqual(log.provider_status, "202")
        self.assertEqual(log.provider_response["message_id"], "msg-123")
        self.assertNotIn("access_token", log.provider_response)
        self.assertNotIn("to", log.provider_response)
        self.assertNotIn("member@example.com", str(log.provider_response))
        self.assertNotIn("secret-value", str(log.provider_response))

    def test_log_template_must_match_trigger_and_channel(self):
        other_trigger = Trigger.objects.create(key="logout", name="Logout")
        log = NotificationLog(
            trigger=other_trigger,
            template=self.template,
            user=self.user,
            channel=NotificationChannel.EMAIL,
        )

        with self.assertRaises(ValidationError):
            log.full_clean()

    def test_deleting_template_or_user_preserves_log_history(self):
        log = NotificationLog.objects.create(
            trigger=self.trigger,
            template=self.template,
            user=self.user,
            channel=NotificationChannel.EMAIL,
            status=NotificationLog.Status.DELIVERED,
        )

        self.template.delete()
        self.user.delete()
        log.refresh_from_db()

        self.assertIsNone(log.template_id)
        self.assertIsNone(log.user_id)
        self.assertEqual(log.trigger_id, self.trigger.id)

    def test_trigger_cannot_be_deleted_while_logs_reference_it(self):
        NotificationLog.objects.create(
            trigger=self.trigger,
            channel=NotificationChannel.EMAIL,
            status=NotificationLog.Status.FAILED,
        )

        with self.assertRaises(ProtectedError):
            self.trigger.delete()

    def test_bulk_insert_also_sanitizes_provider_response(self):
        NotificationLog.objects.bulk_create(
            [
                NotificationLog(
                    trigger=self.trigger,
                    channel=NotificationChannel.EMAIL,
                    provider_response={"api_key": "private-value", "message_id": "msg-456"},
                )
            ]
        )
        log = NotificationLog.objects.get(trigger=self.trigger)

        self.assertEqual(log.provider_response, {"message_id": "msg-456"})
