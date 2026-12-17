import os
from unittest.mock import Mock, patch

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied
from django.test import TestCase

from notifications.dispatcher import dispatch_trigger_event
from notifications.models import NotificationChannel, NotificationLog, NotificationTemplate
from notifications.providers import ProviderResult
from triggers.models import Trigger


def approved_whatsapp_data(text="Welcome"):
    return {
        "name": "login_welcome",
        "language": "en_US",
        "category": "UTILITY",
        "status": "APPROVED",
        "components": [{"type": "BODY", "text": text}],
    }


class NotificationDispatcherTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="member",
            password="test-password",
            first_name="Ada",
            last_name="Lovelace",
            email="ada@example.test",
        )
        self.trigger = Trigger.objects.create(key="login", name="Login")
        self.whatsapp_template = NotificationTemplate.objects.create(
            trigger=self.trigger,
            channel=NotificationChannel.WHATSAPP,
            whatsapp_template=approved_whatsapp_data("Welcome {{1}}"),
            variable_mappings={"1": "user.first_name"},
        )
        self.email_template = NotificationTemplate.objects.create(
            trigger=self.trigger,
            channel=NotificationChannel.EMAIL,
            subject="Welcome {{first_name}}",
            body="Hello {{first_name}} from {{source}} at {{site_name}}",
            variable_mappings={
                "first_name": "user.first_name",
                "source": "event.source",
                "site_name": "recipient.site_name",
            },
        )
        self.push_template = NotificationTemplate.objects.create(
            trigger=self.trigger,
            channel=NotificationChannel.WEB_PUSH,
            title="Welcome {{first_name}}",
            body="You signed in.",
            variable_mappings={"first_name": "user.first_name"},
        )

    def make_provider(self, result):
        provider = Mock()
        provider.send.return_value = result
        return provider

    def test_dispatch_renders_and_logs_each_enabled_channel(self):
        providers = {
            NotificationChannel.WHATSAPP: self.make_provider(
                ProviderResult(
                    status=NotificationLog.Status.ACCEPTED,
                    provider_status="202",
                    provider_message_id="wamid.abc123",
                    provider_response={"message_id": "wamid.abc123"},
                )
            ),
            NotificationChannel.EMAIL: self.make_provider(
                ProviderResult(
                    status=NotificationLog.Status.DELIVERED,
                    provider_status="sent",
                    provider_message_id="mail-123",
                )
            ),
            NotificationChannel.WEB_PUSH: self.make_provider(
                ProviderResult(status=NotificationLog.Status.ACCEPTED, provider_status="accepted")
            ),
        }

        report = dispatch_trigger_event(
            "login",
            user=self.user,
            recipient_context={
                "email": self.user.email,
                "phone": "+15555550123",
                "site_name": "StarClinch",
            },
            event_context={"source": "website"},
            provider_services=providers,
        )

        self.assertEqual(len(report.logs), 3)
        self.assertEqual(
            [log.channel for log in report.logs],
            [NotificationChannel.WHATSAPP, NotificationChannel.EMAIL, NotificationChannel.WEB_PUSH],
        )
        self.assertEqual(report.logs[0].provider_message_id, "wamid.abc123")
        self.assertEqual(report.logs[0].status, NotificationLog.Status.ACCEPTED)
        self.assertEqual(report.logs[1].status, NotificationLog.Status.DELIVERED)
        self.assertEqual(report.logs[2].status, NotificationLog.Status.ACCEPTED)

        whatsapp_message = providers[NotificationChannel.WHATSAPP].send.call_args.kwargs["message"]
        self.assertEqual(whatsapp_message.whatsapp_template["name"], "login_welcome")
        self.assertEqual(whatsapp_message.variables, {"1": "Ada"})
        email_message = providers[NotificationChannel.EMAIL].send.call_args.kwargs["message"]
        self.assertEqual(email_message.subject, "Welcome Ada")
        self.assertEqual(email_message.body, "Hello Ada from website at StarClinch")
        push_message = providers[NotificationChannel.WEB_PUSH].send.call_args.kwargs["message"]
        self.assertEqual(push_message.title, "Welcome Ada")

    def test_provider_failure_does_not_stop_other_channel_attempts(self):
        failing_provider = Mock()
        failing_provider.send.side_effect = RuntimeError("access_token=never-log-this")
        email_provider = self.make_provider(
            ProviderResult(status=NotificationLog.Status.ACCEPTED, provider_status="accepted")
        )
        push_provider = self.make_provider(
            ProviderResult(status=NotificationLog.Status.DELIVERED, provider_status="delivered")
        )

        report = dispatch_trigger_event(
            "login",
            user=self.user,
            recipient_context={"site_name": "StarClinch"},
            event_context={"source": "website"},
            provider_services={
                NotificationChannel.WHATSAPP: failing_provider,
                NotificationChannel.EMAIL: email_provider,
                NotificationChannel.WEB_PUSH: push_provider,
            },
        )

        self.assertEqual(len(report.logs), 3)
        self.assertEqual(report.logs[0].status, NotificationLog.Status.FAILED)
        self.assertEqual(report.logs[0].error_details["code"], "provider_error")
        self.assertNotIn("never-log-this", str(report.logs[0].error_details))
        email_provider.send.assert_called_once()
        push_provider.send.assert_called_once()

    def test_each_channel_can_fail_independently_without_blocking_the_others(self):
        for failed_channel in NotificationChannel.values:
            with self.subTest(channel=failed_channel):
                providers = {
                    channel: self.make_provider(
                        ProviderResult(status=NotificationLog.Status.ACCEPTED, provider_status="accepted")
                    )
                    for channel in NotificationChannel.values
                }
                providers[failed_channel].send.side_effect = RuntimeError("provider credential should not leak")

                report = dispatch_trigger_event(
                    "login",
                    user=self.user,
                    recipient_context={"email": self.user.email, "phone": "+15555550123", "site_name": "StarClinch"},
                    event_context={"source": "website"},
                    provider_services=providers,
                )

                self.assertEqual(len(report.logs), 3)
                statuses = {log.channel: log.status for log in report.logs}
                self.assertEqual(statuses[failed_channel], NotificationLog.Status.FAILED)
                for channel, provider in providers.items():
                    provider.send.assert_called_once()
                    if channel != failed_channel:
                        self.assertEqual(statuses[channel], NotificationLog.Status.ACCEPTED)

    def test_provider_metadata_is_sanitized_before_it_is_logged(self):
        provider = self.make_provider(
            ProviderResult(
                status=NotificationLog.Status.FAILED,
                provider_status="failed",
                provider_message_id="ada@example.test",
                provider_response={"access_token": "secret-token", "message_id": "safe-id"},
                error_details={"message": "Could not deliver to ada@example.test with Bearer secret-token"},
            )
        )

        report = dispatch_trigger_event(
            "login",
            user=self.user,
            provider_services={NotificationChannel.WHATSAPP: provider},
        )
        log = report.logs[0]

        self.assertEqual(log.provider_response, {"message_id": "safe-id"})
        self.assertNotIn("ada@example.test", log.provider_message_id)
        self.assertNotIn("secret-token", str(log.error_details))
        self.assertNotIn("ada@example.test", str(log.error_details))

    def test_missing_and_disabled_templates_are_skipped(self):
        self.email_template.is_enabled = False
        self.email_template.save()
        self.push_template.delete()
        self.whatsapp_template.is_enabled = False
        self.whatsapp_template.save()

        report = dispatch_trigger_event("login", user=self.user)

        self.assertEqual(report.logs, [])
        self.assertEqual(
            report.skipped_channels,
            {
                NotificationChannel.WHATSAPP: "disabled",
                NotificationChannel.EMAIL: "disabled",
                NotificationChannel.WEB_PUSH: "missing_template",
            },
        )

    def test_reenabling_a_channel_resumes_provider_attempts(self):
        self.email_template.is_enabled = False
        self.email_template.save()
        email_provider = self.make_provider(
            ProviderResult(status=NotificationLog.Status.ACCEPTED, provider_status="accepted")
        )

        skipped = dispatch_trigger_event(
            "login",
            user=self.user,
            recipient_context={"site_name": "StarClinch"},
            event_context={"source": "website"},
            provider_services={NotificationChannel.EMAIL: email_provider},
        )
        self.assertEqual(skipped.skipped_channels[NotificationChannel.EMAIL], "disabled")
        email_provider.send.assert_not_called()

        self.email_template.is_enabled = True
        self.email_template.save()
        attempted = dispatch_trigger_event(
            "login",
            user=self.user,
            recipient_context={"site_name": "StarClinch"},
            event_context={"source": "website"},
            provider_services={NotificationChannel.EMAIL: email_provider},
        )
        email_log = next(log for log in attempted.logs if log.channel == NotificationChannel.EMAIL)
        self.assertNotIn(NotificationChannel.EMAIL, attempted.skipped_channels)
        self.assertEqual(email_log.status, NotificationLog.Status.ACCEPTED)
        email_provider.send.assert_called_once()

    @patch.dict(os.environ, {"WHATSAPP_ACCESS_TOKEN": "", "PHONE_NUMBER_ID": ""})
    def test_unconfigured_default_provider_creates_not_configured_log(self):
        self.email_template.is_enabled = False
        self.email_template.save()
        self.push_template.is_enabled = False
        self.push_template.save()

        report = dispatch_trigger_event("login", user=self.user)

        self.assertEqual(len(report.logs), 1)
        self.assertEqual(report.logs[0].status, NotificationLog.Status.NOT_CONFIGURED)
        self.assertEqual(report.logs[0].error_details["code"], "provider_not_configured")

    def test_inactive_trigger_and_anonymous_user_are_rejected(self):
        anonymous = get_user_model().objects.none().first()
        with self.assertRaises(PermissionDenied):
            dispatch_trigger_event("login", user=anonymous)

        self.trigger.is_active = False
        self.trigger.save()
        with self.assertRaises(Trigger.DoesNotExist):
            dispatch_trigger_event("login", user=self.user)
