from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models.deletion import ProtectedError
from django.test import TestCase

from notifications.models import NotificationChannel, NotificationLog, NotificationTemplate
from triggers.models import Trigger


class NotificationTemplateModelTests(TestCase):
    def setUp(self):
        self.trigger = Trigger.objects.create(key="login", name="Login")

    def test_trigger_can_have_one_template_for_each_channel(self):
        templates = [
            NotificationTemplate.objects.create(trigger=self.trigger, channel=NotificationChannel.WHATSAPP, body="Welcome"),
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
        NotificationTemplate.objects.create(trigger=self.trigger, channel=NotificationChannel.WHATSAPP, body="First")
        duplicate = NotificationTemplate(
            trigger=self.trigger,
            channel=NotificationChannel.WHATSAPP,
            body="Second",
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
            body="Hello {first_name}",
            variable_mappings={"first_name": "user.first_name"},
        )
        template.full_clean()

        template.variable_mappings = {"__import__": "os.system"}
        with self.assertRaises(ValidationError):
            template.full_clean()

    def test_variable_mappings_must_be_a_flat_json_object(self):
        template = NotificationTemplate(
            trigger=self.trigger,
            channel=NotificationChannel.WHATSAPP,
            body="Hello",
            variable_mappings=["user.first_name"],
        )

        with self.assertRaises(ValidationError):
            template.full_clean()

    def test_variable_mappings_cannot_reference_secrets(self):
        template = NotificationTemplate(
            trigger=self.trigger,
            channel=NotificationChannel.WHATSAPP,
            body="Hello",
            variable_mappings={"credential": "user.access_token"},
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
