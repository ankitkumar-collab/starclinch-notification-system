import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def remove_legacy_vapid_subscriptions(apps, schema_editor):
    # The old rows contain VAPID endpoints and keys, not OneSignal subscription IDs.
    # They cannot be used by OneSignal and browsers must opt in again after this change.
    apps.get_model("push", "PushSubscription").objects.using(schema_editor.connection.alias).all().delete()


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("push", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(remove_legacy_vapid_subscriptions, migrations.RunPython.noop),
        migrations.RemoveField(model_name="pushsubscription", name="endpoint"),
        migrations.RemoveField(model_name="pushsubscription", name="endpoint_hash"),
        migrations.RemoveField(model_name="pushsubscription", name="p256dh_key"),
        migrations.RemoveField(model_name="pushsubscription", name="auth_key"),
        migrations.AddField(
            model_name="pushsubscription",
            name="onesignal_subscription_id",
            field=models.UUIDField(default=None, unique=True),
            preserve_default=False,
        ),
    ]
