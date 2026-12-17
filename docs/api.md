# API documentation

All endpoints return JSON. DRF errors use `{"error":{"code":"...","message":"...","details":{...}}}`; `details` is present for field validation errors. Authentication and current-user responses use `Cache-Control: no-store`.

## Session authentication

The API uses Django session authentication only; it does not issue bearer or DRF token credentials. The session ID is set in an HttpOnly cookie. The React app first calls the CSRF endpoint, reads the `csrftoken` cookie, and sends it in `X-CSRFToken` on login/logout POST requests. The CSRF token is not included in a JSON body. Credentialed browser requests must use `credentials: "include"`.

| Method | Path | Access | Result |
| --- | --- | --- | --- |
| `GET` | `/api/auth/csrf/` | Public | Sets the CSRF cookie; body is `{"status":"ready"}`. |
| `POST` | `/api/auth/login/` | Public + CSRF | Accepts `username` and `password`; establishes a session, dispatches the `login` trigger, and returns a safe user profile. Invalid credentials return a generic error. |
| `GET` | `/api/auth/me/` | Authenticated session | Returns the current session user’s safe profile. |
| `POST` | `/api/auth/logout/` | Authenticated session + CSRF | Dispatches the `logout` trigger before flushing the session. Accepts an optional `subscription_id` to deactivate only this browser's OneSignal subscription after dispatch. |
| `POST` | `/api/push/subscriptions/` | Authenticated session + CSRF | Accepts `subscription_id`; associates the browser subscription with the current user. |
| `DELETE` | `/api/push/subscriptions/` | Authenticated session + CSRF | Accepts `subscription_id`; marks only the current user's subscription inactive. |

Profiles contain `id`, `username`, `first_name`, `last_name`, and `is_staff`. Passwords, session IDs, and credentials are never returned in JSON. Login is throttled to five attempts per minute using Django’s configured cache.

## Administrator API

Every route below requires an authenticated Django staff user (`is_staff=true`), including list/detail reads, creates, edits, toggles, and test-send. There is no delete method. Template fields and variable mappings are validated by the model serializer.

| Method | Path | Purpose |
| --- | --- | --- |
| `GET`, `POST` | `/api/admin/triggers/` | List or create triggers. |
| `GET`, `PUT`, `PATCH` | `/api/admin/triggers/{id}/` | Read or edit a trigger, including `is_active`. |
| `GET`, `POST` | `/api/admin/templates/` | List or create channel templates. |
| `GET`, `PUT`, `PATCH` | `/api/admin/templates/{id}/` | Read or edit a template, including `is_enabled`. |
| `POST` | `/api/admin/templates/{id}/test-send/` | Test-sends configured WhatsApp, Email, or Web Push template. |

WhatsApp test-send requires `{"phone":"+15551234567"}`; Email test-send requires `{"email":"recipient@example.com"}`. Web Push test-send accepts optional `recipient_context` and `event_context` objects and targets the administrator's own active browser subscription. A `202` response means the selected provider accepted the request for processing; it does not confirm delivery. The response never includes provider credentials. Configure WhatsApp using [WhatsApp sandbox setup](whatsapp-sandbox.md), email using [email provider setup](email-provider-setup.md), and browser push using [OneSignal Web Push setup](onesignal-web-push.md).

Templates require a trigger ID, a supported channel, and `is_enabled` (defaults to `true`). Each trigger can have at most one template per channel. Email requires `subject` and `body`; Web Push requires `title` and `body`. Named variables use `{{first_name}}` syntax and must have a matching safe mapping such as `{"first_name":"user.first_name"}`.

WhatsApp content is stored in the provider template structure, not in the generic `body` field. Supply the name, language, category, `APPROVED` status, and component list from an approved Meta template, for example:

```json
{
  "trigger": 1,
  "channel": "whatsapp",
  "whatsapp_template": {
    "name": "login_welcome",
    "language": "en_US",
    "category": "UTILITY",
    "status": "APPROVED",
    "components": [{"type": "BODY", "text": "Welcome back, {{1}}"}]
  },
  "variable_mappings": {"1": "user.first_name"},
  "is_enabled": true
}
```

WhatsApp variables use sequential numbered placeholders (`{{1}}`, `{{2}}`, ...). The API validates the supplied structure but does not contact Meta to verify approval. Test-send uses the configured WhatsApp service; without credentials it returns `provider_not_configured`. A provider acceptance response is not a delivery receipt.

Trigger `key` values are unique lowercase event identifiers containing letters, digits, and underscores, beginning with a letter. To create the two demo triggers, an authenticated staff user can `POST` these JSON bodies to `/api/admin/triggers/`:

```json
{"key":"login","name":"Login","description":"User signs in on the website."}
{"key":"logout","name":"Logout","description":"User signs out of the website."}
```

List, retrieve, create, and update responses use the same trigger object shape: `id`, `key`, `name`, `description`, `is_active`, `created_at`, and `updated_at`. `key` and `name` are required on create; `description` is optional and `is_active` defaults to `true`.

Login and logout dispatch synchronously using the authenticated user as the recipient. The dispatcher attempts each enabled template independently, skips missing or disabled templates, and creates one sanitized `NotificationLog` per attempted channel. The user's email and optional `phone_number` (set in Django admin in international E.164 format) populate recipient context; the user's OneSignal subscriptions are selected by the backend. Provider acceptance does not confirm delivery.

`GET /api/health/` is public and returns `{"status":"ok"}`.

## Data model

The database relationships and deletion behavior are documented in [architecture.md](architecture.md). Template variable mappings use flat JSON objects whose values are validated dotted field paths; provider response JSON is sanitized before ORM persistence.
