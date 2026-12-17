import uuid

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from rest_framework.test import APITestCase

from push.models import PushSubscription


class PushSubscriptionModelTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="push-user", password="local-test-password")
        self.subscription_id = uuid.uuid4()

    def test_subscription_stores_only_onesignal_id_and_owner(self):
        subscription = PushSubscription.objects.create(
            user=self.user,
            onesignal_subscription_id=self.subscription_id,
        )

        self.assertEqual(subscription.user, self.user)
        self.assertEqual(subscription.onesignal_subscription_id, self.subscription_id)
        self.assertTrue(subscription.is_active)
        self.assertFalse(hasattr(subscription, "endpoint"))

    def test_database_prevents_duplicate_onesignal_subscription_ids(self):
        PushSubscription.objects.create(user=self.user, onesignal_subscription_id=self.subscription_id)
        duplicate = PushSubscription(user=self.user, onesignal_subscription_id=self.subscription_id)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                duplicate.save()

    def test_deleting_user_removes_subscriptions(self):
        subscription = PushSubscription.objects.create(user=self.user, onesignal_subscription_id=self.subscription_id)

        self.user.delete()

        self.assertFalse(PushSubscription.objects.filter(pk=subscription.pk).exists())


class PushSubscriptionApiTests(APITestCase):
    endpoint = "/api/push/subscriptions/"

    def setUp(self):
        user_model = get_user_model()
        self.user = user_model.objects.create_user(username="push-api-user", password="local-test-password")
        self.other_user = user_model.objects.create_user(username="push-other-user", password="local-test-password")
        self.subscription_id = uuid.uuid4()

    def test_subscription_registration_uses_authenticated_user_not_request_user_id(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.post(
            self.endpoint,
            {"subscription_id": str(self.subscription_id), "user_id": self.other_user.pk},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {"status": "subscribed"})
        subscription = PushSubscription.objects.get(onesignal_subscription_id=self.subscription_id)
        self.assertEqual(subscription.user, self.user)

    def test_invalid_subscription_id_is_rejected(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.post(self.endpoint, {"subscription_id": "not-a-uuid"}, format="json")

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["error"]["code"], "validation_error")

    def test_subscription_can_be_unsubscribed_only_by_its_owner(self):
        PushSubscription.objects.create(user=self.user, onesignal_subscription_id=self.subscription_id)
        self.client.force_authenticate(user=self.other_user)

        response = self.client.delete(self.endpoint, {"subscription_id": str(self.subscription_id)}, format="json")

        self.assertEqual(response.status_code, 404)
        self.assertTrue(PushSubscription.objects.get(onesignal_subscription_id=self.subscription_id).is_active)

        self.client.force_authenticate(user=self.user)
        response = self.client.delete(self.endpoint, {"subscription_id": str(self.subscription_id)}, format="json")

        self.assertEqual(response.status_code, 200)
        self.assertFalse(PushSubscription.objects.get(onesignal_subscription_id=self.subscription_id).is_active)

    def test_unauthenticated_user_cannot_register_or_remove_subscriptions(self):
        create_response = self.client.post(self.endpoint, {"subscription_id": str(self.subscription_id)}, format="json")
        delete_response = self.client.delete(self.endpoint, {"subscription_id": str(self.subscription_id)}, format="json")

        self.assertEqual(create_response.status_code, 403)
        self.assertEqual(delete_response.status_code, 403)
