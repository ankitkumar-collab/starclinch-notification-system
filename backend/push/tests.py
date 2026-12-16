import hashlib

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from push.models import PushSubscription


class PushSubscriptionModelTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="push-user", password="local-test-password")
        self.endpoint = "https://push.example.test/subscription/abc123"

    def make_subscription(self, **overrides):
        values = {
            "user": self.user,
            "endpoint": self.endpoint,
            "p256dh_key": "BEl6aBCdef_0123456789",
            "auth_key": "abcDEF0123456789_-",
        }
        values.update(overrides)
        return PushSubscription.objects.create(**values)

    def test_subscription_is_linked_to_user_and_hashes_endpoint(self):
        subscription = self.make_subscription()

        self.assertEqual(subscription.user, self.user)
        self.assertEqual(subscription.endpoint_hash, hashlib.sha256(self.endpoint.encode()).hexdigest())
        self.assertTrue(subscription.is_active)

    def test_subscription_endpoint_must_use_https(self):
        with self.assertRaises(ValidationError):
            self.make_subscription(endpoint="http://push.example.test/subscription/abc123")

    def test_subscription_keys_must_be_base64url(self):
        with self.assertRaises(ValidationError):
            self.make_subscription(auth_key="not a valid key!")

    def test_database_prevents_duplicate_endpoints(self):
        self.make_subscription()
        duplicate = PushSubscription(
            user=self.user,
            endpoint=self.endpoint,
            endpoint_hash=hashlib.sha256(self.endpoint.encode()).hexdigest(),
            p256dh_key="BEl6aBCdef_0123456789",
            auth_key="abcDEF0123456789_-",
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                PushSubscription.objects.bulk_create([duplicate])

    def test_deleting_user_removes_subscriptions(self):
        subscription = self.make_subscription()

        self.user.delete()

        self.assertFalse(PushSubscription.objects.filter(pk=subscription.pk).exists())
