import io
import json
import os
import socket
import uuid
from types import SimpleNamespace
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from django.contrib.auth import get_user_model
from django.test import TestCase

from notifications.models import NotificationChannel, NotificationLog
from notifications.onesignal_push import ONESIGNAL_MESSAGES_URL, OneSignalWebPushService
from notifications.providers import NotConfiguredProvider, get_provider_service
from notifications.rendering import RenderedMessage
from push.models import PushSubscription


class FakeResponse:
    def __init__(self, payload, status=200):
        self.status = status
        self.payload = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def getcode(self):
        return self.status

    def read(self, size=-1):
        return self.payload[:size]


class OneSignalWebPushServiceTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="push-target", password="local-test-password")
        self.subscription = PushSubscription.objects.create(
            user=self.user,
            onesignal_subscription_id=uuid.uuid4(),
        )
        self.template = SimpleNamespace(channel=NotificationChannel.WEB_PUSH)
        self.message = RenderedMessage(
            channel=NotificationChannel.WEB_PUSH,
            title="Welcome Ada",
            body="You signed in.",
        )
        self.http_open = Mock(return_value=FakeResponse({"id": "onesignal-message-123", "recipients": 1}))
        self.service = OneSignalWebPushService(
            "d9428888-122b-4ec2-8e72-3f7e9f6d0a11",
            "test-onesignal-rest-key",
            http_open=self.http_open,
        )

    def send(self, **kwargs):
        return self.service.send(
            template=kwargs.get("template", self.template),
            message=kwargs.get("message", self.message),
            user=kwargs.get("user", self.user),
        )

    def test_sends_rendered_title_body_to_registered_web_subscriptions(self):
        result = self.send()

        self.assertEqual(result.status, NotificationLog.Status.ACCEPTED)
        self.assertEqual(result.provider_status, "accepted")
        self.assertEqual(result.provider_message_id, "onesignal-message-123")
        self.assertNotIn("test-onesignal-rest-key", str(result))
        request = self.http_open.call_args.args[0]
        self.assertEqual(request.full_url, ONESIGNAL_MESSAGES_URL)
        self.assertEqual(request.get_header("Authorization"), "Key test-onesignal-rest-key")
        self.assertEqual(
            json.loads(request.data),
            {
                "app_id": "d9428888-122b-4ec2-8e72-3f7e9f6d0a11",
                "target_channel": "push",
                "isAnyWeb": True,
                "include_subscription_ids": [str(self.subscription.onesignal_subscription_id)],
                "headings": {"en": "Welcome Ada"},
                "contents": {"en": "You signed in."},
            },
        )

    def test_unsubscribed_browser_is_not_sent_to_provider(self):
        self.subscription.is_active = False
        self.subscription.save()

        result = self.send()

        self.assertEqual(result.status, NotificationLog.Status.FAILED)
        self.assertEqual(result.error_details["code"], "unsubscribed")
        self.http_open.assert_not_called()

    def test_missing_message_id_marks_subscription_inactive(self):
        self.http_open.return_value = FakeResponse({"recipients": 0})

        result = self.send()

        self.assertEqual(result.status, NotificationLog.Status.FAILED)
        self.assertEqual(result.error_details["code"], "invalid_subscription")
        self.subscription.refresh_from_db()
        self.assertFalse(self.subscription.is_active)

    def test_invalid_subscription_error_deactivates_active_browser_row(self):
        self.http_open.side_effect = HTTPError(
            ONESIGNAL_MESSAGES_URL,
            400,
            "Bad Request",
            {},
            io.BytesIO(b'{"errors":["No valid subscriptions found"]}'),
        )

        result = self.send()

        self.assertEqual(result.error_details["code"], "invalid_subscription")
        self.subscription.refresh_from_db()
        self.assertFalse(self.subscription.is_active)

    def test_authentication_and_rate_limit_failures_are_normalized(self):
        self.http_open.side_effect = HTTPError(
            ONESIGNAL_MESSAGES_URL,
            401,
            "Unauthorized",
            {},
            io.BytesIO(b'{"errors":["test-onesignal-rest-key rejected"]}'),
        )
        auth_failure = self.send()
        self.assertEqual(auth_failure.provider_status, "authentication_error")
        self.assertNotIn("test-onesignal-rest-key", str(auth_failure))

        self.http_open.side_effect = HTTPError(
            ONESIGNAL_MESSAGES_URL, 429, "Too Many Requests", {}, io.BytesIO(b'{"errors":["retry later"]}')
        )
        rate_limited = self.send()
        self.assertEqual(rate_limited.error_details["code"], "rate_limited")

    def test_timeout_is_normalized_without_exception_text(self):
        self.http_open.side_effect = socket.timeout("test-onesignal-rest-key timeout")

        result = self.send()

        self.assertEqual(result.provider_status, "timeout")
        self.assertNotIn("test-onesignal-rest-key", str(result))

    def test_invalid_template_or_message_data_does_not_send(self):
        wrong_template = SimpleNamespace(channel=NotificationChannel.EMAIL)
        result = self.send(template=wrong_template)
        self.assertEqual(result.error_details["code"], "invalid_template")

        result = self.send(message=RenderedMessage(channel=NotificationChannel.WEB_PUSH, title="", body=""))
        self.assertEqual(result.error_details["code"], "invalid_message")
        self.http_open.assert_not_called()

    def test_provider_factory_requires_both_onesignal_settings(self):
        with patch.dict(
            os.environ,
            {
                "ONESIGNAL_APP_ID": "d9428888-122b-4ec2-8e72-3f7e9f6d0a11",
                "ONESIGNAL_REST_API_KEY": "",
            },
        ):
            provider = get_provider_service(NotificationChannel.WEB_PUSH)
        self.assertIsInstance(provider, NotConfiguredProvider)

        with patch.dict(
            os.environ,
            {
                "ONESIGNAL_APP_ID": "d9428888-122b-4ec2-8e72-3f7e9f6d0a11",
                "ONESIGNAL_REST_API_KEY": "configured-rest-key",
            },
        ):
            provider = get_provider_service(NotificationChannel.WEB_PUSH)
        self.assertIsInstance(provider, OneSignalWebPushService)
        self.assertTrue(provider.is_configured)

