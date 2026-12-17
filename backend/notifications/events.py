"""Website authentication event dispatch with safe recipient context."""

import logging

from notifications.dispatcher import dispatch_trigger_event


logger = logging.getLogger(__name__)


def dispatch_user_event(trigger_key, user):
    """Dispatch an auth event using recipient details from the authenticated user."""
    try:
        recipient_context = {
            "email": user.email,
            "phone": user.phone_number,
        }
        return dispatch_trigger_event(
            trigger_key,
            user=user,
            recipient_context=recipient_context,
            event_context={"event": trigger_key},
        )
    except Exception:
        # Auth should complete even if trigger configuration or notification persistence fails.
        logger.warning("Could not dispatch website event trigger=%s user_id=%s", trigger_key, user.pk)
        return None
