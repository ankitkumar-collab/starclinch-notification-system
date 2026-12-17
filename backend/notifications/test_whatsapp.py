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
from notifications.whatsapp import GRAPH_API_VERSION, WhatsAppCloudAPIService


def make_template(data=None):
    return SimpleNamespace(
        channel=NotificationChannel.WHATSAPP,
        whatsapp_template=data or {
            "name": "login_welcome",
            "language": "en_US",
            "category": "UTILITY",
            "status": "APPROVED",
            "components": [
                {"type": "HEADER", "format": "TEXT", "text": "Hello {{1}}"},
                {"type": "BODY", "text": "Welcome {{2}}"},
                {"type": "FOOTER", "text": "StarClinch"},
                {"type": "BUTTONS", "buttons": [{"type": "URL", "url": "https://example.test/{{3}}"}]},
            ],
        },
    )


def make_message(template=None, variables=None):
    template = template or make_template().whatsapp_template
    return RenderedMessage(
        channel=NotificationChannel.WHATSAPP,
        whatsapp_template=template,
        variables=variables or {"1": "Ada", "2": "Welcome back", "3": "login-code"},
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


class WhatsAppCloudAPIServiceTests(TestCase):
    def setUp(self):
        self.http_open = Mock(return_value=FakeResponse({"messages": [{"id": "wamid.test-123", "message_status": "accepted"}]}))
        self.service = WhatsAppCloudAPIService("test-access-token", "123456789012345", http_open=self.http_open)
        self.template = make_template()
        self.message = make_message(self.template.whatsapp_template)

    def send(self, **kwargs):
        return self.service.send(
            template=kwargs.get("template", self.template),
            message=kwargs.get("message", self.message),
            recipient_context=kwargs.get("recipient_context", {"phone": "+1 (555) 123-4567"}),
        )

    def test_sends_approved_template_with_header_body_and_dynamic_url_parameters(self):
        result = self.send()

        self.assertEqual(result.status, NotificationLog.Status.ACCEPTED)
        self.assertEqual(result.provider_message_id, "wamid.test-123")
        self.assertEqual(result.provider_status, "accepted")
        request = self.http_open.call_args.args[0]
        self.assertEqual(
            request.full_url,
            f"https://graph.facebook.com/{GRAPH_API_VERSION}/123456789012345/messages",
        )
        self.assertEqual(request.get_header("Authorization"), "Bearer test-access-token")
        payload = json.loads(request.data)
        self.assertEqual(payload["to"], "15551234567")
        self.assertEqual(payload["messaging_product"], "whatsapp")
        self.assertEqual(payload["template"]["name"], "login_welcome")
        self.assertEqual(payload["template"]["language"], {"code": "en_US"})
        self.assertEqual(
            payload["template"]["components"],
            [
                {"type": "header", "parameters": [{"type": "text", "text": "Ada"}]},
                {"type": "body", "parameters": [{"type": "text", "text": "Welcome back"}]},
                {
                    "type": "button",
                    "sub_type": "url",
                    "index": "0",
                    "parameters": [{"type": "text", "text": "login-code"}],
                },
            ],
        )

    def test_sends_template_without_components_when_there_are_no_parameters(self):
        template_data = {
            "name": "login_notice",
            "language": "en_US",
            "category": "UTILITY",
            "status": "APPROVED",
            "components": [{"type": "BODY", "text": "You signed in."}],
        }
        result = self.send(
            template=make_template(template_data),
            message=make_message(template_data, {}),
        )

        self.assertEqual(result.status, NotificationLog.Status.ACCEPTED)
        payload = json.loads(self.http_open.call_args.args[0].data)
        self.assertNotIn("components", payload["template"])

    def test_invalid_recipient_prevents_network_call(self):
        result = self.send(recipient_context={"phone": "555-12"})

        self.assertEqual(result.status, NotificationLog.Status.FAILED)
        self.assertEqual(result.error_details["code"], "invalid_recipient")
        self.http_open.assert_not_called()

    def test_missing_credentials_return_not_configured_without_network_call(self):
        service = WhatsAppCloudAPIService("", "")
        result = service.send(template=self.template, message=self.message, recipient_context={"phone": "+15551234567"})

        self.assertEqual(result.status, NotificationLog.Status.NOT_CONFIGURED)
        self.assertEqual(result.error_details["code"], "provider_not_configured")
        with patch.dict(os.environ, {"WHATSAPP_ACCESS_TOKEN": "", "PHONE_NUMBER_ID": ""}):
            self.assertIsInstance(get_provider_service("whatsapp"), NotConfiguredProvider)
        self.http_open.assert_not_called()

    def test_expired_or_invalid_token_is_normalized_without_returning_provider_body(self):
        self.http_open.side_effect = HTTPError(
            "https://graph.facebook.com/messages",
            401,
            "Unauthorized",
            {},
            io.BytesIO(b'{"error":{"message":"expired token test-access-token","type":"OAuthException","code":190}}'),
        )

        result = self.send()

        self.assertEqual(result.status, NotificationLog.Status.FAILED)
        self.assertEqual(result.provider_status, "authentication_error")
        self.assertEqual(result.error_details["code"], "authentication_failed")
        self.assertNotIn("test-access-token", str(result))

    def test_rate_limit_and_generic_http_errors_are_normalized(self):
        self.http_open.side_effect = HTTPError(
            "https://graph.facebook.com/messages", 429, "Too Many Requests", {}, io.BytesIO(b'{"error":{"code":4}}')
        )
        rate_limited = self.send()
        self.assertEqual(rate_limited.provider_status, "rate_limited")
        self.assertEqual(rate_limited.error_details["code"], "rate_limited")

        self.http_open.side_effect = HTTPError(
            "https://graph.facebook.com/messages", 400, "Bad Request", {}, io.BytesIO(b'{"error":{"code":100,"message":"phone number leaked"}}')
        )
        failed = self.send()
        self.assertEqual(failed.provider_status, "http_error")
        self.assertNotIn("phone number leaked", str(failed))

    def test_timeout_returns_failure_without_leaking_exception_details(self):
        self.http_open.side_effect = socket.timeout("test-access-token timed out")

        result = self.send()

        self.assertEqual(result.provider_status, "timeout")
        self.assertEqual(result.error_details["code"], "timeout")
        self.assertNotIn("test-access-token", str(result))

    def test_unapproved_template_and_missing_parameters_are_rejected_locally(self):
        unapproved = dict(self.template.whatsapp_template, status="PENDING")
        result = self.send(
            template=make_template(unapproved),
            message=make_message(unapproved),
        )
        self.assertEqual(result.error_details["code"], "invalid_template_data")
        self.http_open.assert_not_called()

        result = self.send(message=make_message(self.template.whatsapp_template, {"1": "Ada"}))
        self.assertEqual(result.error_details["code"], "invalid_template_data")
        self.http_open.assert_not_called()

    @patch.dict(os.environ, {"WHATSAPP_ACCESS_TOKEN": "configured-token", "PHONE_NUMBER_ID": "123456"})
    def test_provider_factory_selects_whatsapp_service_when_configured(self):
        from notifications.providers import get_provider_service

        service = get_provider_service("whatsapp")
        self.assertIsInstance(service, WhatsAppCloudAPIService)
        self.assertTrue(service.is_configured)
