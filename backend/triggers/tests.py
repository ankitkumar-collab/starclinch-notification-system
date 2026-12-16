from django.core.exceptions import ValidationError
from django.test import TestCase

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
