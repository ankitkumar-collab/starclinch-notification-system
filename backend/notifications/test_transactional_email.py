import io
import json
import os
import socket
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from notifications.models import NotificationChannel, NotificationLog
from notifications.providers import NotConfiguredProvider, get_provider_service
from notifications.rendering import RenderedMessage
from notifications.transactional_email import (
    BREVO_URL,
    EMAIL_PROVIDER_BREVO,
    EMAIL_PROVIDER_POSTMARK,
    POSTMARK_URL,
    TransactionalEmailService,
)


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


class TransactionalEmailServiceTests(TestCase):
    def setUp(self):
        self.template = SimpleNamespace(channel=NotificationChannel.EMAIL)
        self.message = RenderedMessage(
            channel=NotificationChannel.EMAIL,
            subject="Welcome Ada",
            body="Hello Ada, your login was successful.",
        )
        self.recipient_context = {"email": "ada@example.test"}

    def service(self, provider, http_open, *, api_key="test-api-credential"):
        sender = "notifications@example.test"
        return TransactionalEmailService(provider, api_key, sender, http_open=http_open)

    def send(self, service, **kwargs):
        return service.send(
            template=kwargs.get("template", self.template),
            message=kwargs.get("message", self.message),
            recipient_context=kwargs.get("recipient_context", self.recipient_context),
        )

    def test_postmark_sends_rendered_subject_and_body_with_verified_sender(self):
        http_open = Mock(return_value=FakeResponse({"ErrorCode": 0, "MessageID": "postmark-message-123"}))
        service = self.service(EMAIL_PROVIDER_POSTMARK, http_open)

        result = self.send(service)

        self.assertEqual(result.status, NotificationLog.Status.ACCEPTED)
        self.assertEqual(result.provider_status, "accepted")
        self.assertEqual(result.provider_message_id, "postmark-message-123")
        request = http_open.call_args.args[0]
        self.assertEqual(request.full_url, POSTMARK_URL)
        self.assertEqual(request.get_header("X-postmark-server-token"), "test-api-credential")
        self.assertNotIn("test-api-credential", str(result))
        self.assertEqual(
            json.loads(request.data),
            {
                "From": "notifications@example.test",
                "To": "ada@example.test",
                "Subject": "Welcome Ada",
                "TextBody": "Hello Ada, your login was successful.",
                "MessageStream": "outbound",
            },
        )

    def test_brevo_sends_rendered_subject_and_body_with_verified_sender(self):
        http_open = Mock(return_value=FakeResponse({"messageId": "brevo-message-123"}, status=201))
        service = self.service(EMAIL_PROVIDER_BREVO, http_open)

        result = self.send(service)

        self.assertEqual(result.status, NotificationLog.Status.ACCEPTED)
        self.assertEqual(result.provider_message_id, "brevo-message-123")
        request = http_open.call_args.args[0]
        self.assertEqual(request.full_url, BREVO_URL)
        self.assertEqual(request.get_header("Api-key"), "test-api-credential")
        self.assertEqual(
            json.loads(request.data),
            {
                "sender": {"email": "notifications@example.test"},
                "to": [{"email": "ada@example.test"}],
                "subject": "Welcome Ada",
                "textContent": "Hello Ada, your login was successful.",
            },
        )

    def test_selected_provider_is_required_and_never_falls_back(self):
        with patch.dict(
            os.environ,
            {
                "EMAIL_PROVIDER": "postmark",
                "POSTMARK_SERVER_TOKEN": "",
                "POSTMARK_FROM_EMAIL": "notifications@example.test",
                "BREVO_API_KEY": "configured-brevo-key",
                "BREVO_FROM_EMAIL": "notifications@example.test",
            },
        ):
            provider = get_provider_service(NotificationChannel.EMAIL)

        self.assertIsInstance(provider, NotConfiguredProvider)
        result = self.send(provider)
        self.assertEqual(result.status, NotificationLog.Status.NOT_CONFIGURED)

    def test_unrecognized_or_missing_provider_does_not_send(self):
        with patch.dict(
            os.environ,
            {
                "EMAIL_PROVIDER": "",
                "POSTMARK_SERVER_TOKEN": "postmark-key",
                "POSTMARK_FROM_EMAIL": "notifications@example.test",
                "BREVO_API_KEY": "brevo-key",
                "BREVO_FROM_EMAIL": "notifications@example.test",
            },
        ):
            provider = get_provider_service(NotificationChannel.EMAIL)

        self.assertIsInstance(provider, NotConfiguredProvider)
        result = self.send(provider)
        self.assertEqual(result.status, NotificationLog.Status.NOT_CONFIGURED)

    def test_invalid_recipient_and_message_are_rejected_without_network(self):
        http_open = Mock()
        service = self.service(EMAIL_PROVIDER_POSTMARK, http_open)

        invalid_recipient = self.send(service, recipient_context={"email": "not-an-email"})
        invalid_subject = self.send(service, message=RenderedMessage(channel="email", subject="", body="body"))
        invalid_body = self.send(service, message=RenderedMessage(channel="email", subject="subject", body=""))

        self.assertEqual(invalid_recipient.error_details["code"], "invalid_recipient")
        self.assertEqual(invalid_subject.error_details["code"], "invalid_message")
        self.assertEqual(invalid_body.error_details["code"], "invalid_message")
        http_open.assert_not_called()

    def test_http_authentication_rate_limit_and_provider_errors_are_sanitized(self):
        http_open = Mock()
        service = self.service(EMAIL_PROVIDER_POSTMARK, http_open)

        http_open.side_effect = HTTPError(
            POSTMARK_URL,
            401,
            "Unauthorized",
            {},
            io.BytesIO(b'{"ErrorCode":10,"Message":"test-api-credential rejected"}'),
        )
        auth_failure = self.send(service)
        self.assertEqual(auth_failure.provider_status, "authentication_error")
        self.assertNotIn("test-api-credential", str(auth_failure))

        http_open.side_effect = HTTPError(
            POSTMARK_URL, 429, "Too Many Requests", {}, io.BytesIO(b'{"ErrorCode":429,"Message":"later"}')
        )
        rate_limited = self.send(service)
        self.assertEqual(rate_limited.error_details["code"], "rate_limited")

        http_open.side_effect = HTTPError(
            POSTMARK_URL, 422, "Unprocessable Entity", {}, io.BytesIO(b'{"ErrorCode":300,"Message":"sender rejected"}')
        )
        rejected = self.send(service)
        self.assertEqual(rejected.error_details["code"], "provider_rejected")
        self.assertNotIn("sender rejected", str(rejected))

    def test_timeout_and_server_failure_return_normalized_results(self):
        http_open = Mock(side_effect=socket.timeout("test-api-credential timeout"))
        service = self.service(EMAIL_PROVIDER_BREVO, http_open)

        timeout_result = self.send(service)
        self.assertEqual(timeout_result.provider_status, "timeout")
        self.assertNotIn("test-api-credential", str(timeout_result))

        http_open.side_effect = HTTPError(
            BREVO_URL, 503, "Unavailable", {}, io.BytesIO(b'{"message":"test-api-credential"}')
        )
        server_failure = self.send(service)
        self.assertEqual(server_failure.error_details["code"], "provider_unavailable")
        self.assertNotIn("test-api-credential", str(server_failure))

    def test_provider_configuration_is_loaded_only_for_selected_provider(self):
        with patch.dict(
            os.environ,
            {
                "EMAIL_PROVIDER": "brevo",
                "BREVO_API_KEY": "brevo-configured-key",
                "BREVO_FROM_EMAIL": "notifications@example.test",
                "POSTMARK_SERVER_TOKEN": "unused-postmark-key",
                "POSTMARK_FROM_EMAIL": "unused@example.test",
            },
        ):
            provider = get_provider_service(NotificationChannel.EMAIL)

        self.assertEqual(provider.provider, EMAIL_PROVIDER_BREVO)
        self.assertEqual(provider.api_key, "brevo-configured-key")
        self.assertTrue(provider.is_configured)
