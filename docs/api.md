# API documentation

All endpoints return JSON. DRF errors use `{"error":{"code":"...","message":"...","details":{...}}}`; `details` is present for field validation errors. Authentication and current-user responses use `Cache-Control: no-store`.

## Session authentication

The API uses Django session authentication only; it does not issue bearer or DRF token credentials. The session ID is set in an HttpOnly cookie. The React app first calls the CSRF endpoint, reads the `csrftoken` cookie, and sends it in `X-CSRFToken` on login/logout POST requests. The CSRF token is not included in a JSON body. Credentialed browser requests must use `credentials: "include"`.

| Method | Path | Access | Result |
| --- | --- | --- | --- |
| `GET` | `/api/auth/csrf/` | Public | Sets the CSRF cookie; body is `{"status":"ready"}`. |
| `POST` | `/api/auth/login/` | Public + CSRF | Accepts `username` and `password`; establishes a session and returns a safe user profile. Invalid credentials return a generic error. |
| `GET` | `/api/auth/me/` | Authenticated session | Returns the current session user’s safe profile. |
| `POST` | `/api/auth/logout/` | Authenticated session + CSRF | Flushes the session and returns `{"status":"logged_out"}`. |

Profiles contain `id`, `username`, `first_name`, `last_name`, and `is_staff`. Passwords, session IDs, and credentials are never returned in JSON. Login is throttled to five attempts per minute using Django’s configured cache.

## Administrator API

Every route below requires an authenticated Django staff user (`is_staff=true`), including list/detail reads, creates, edits, toggles, and test-send. There is no delete method. Template fields and variable mappings are validated by the model serializer.

| Method | Path | Purpose |
| --- | --- | --- |
| `GET`, `POST` | `/api/admin/triggers/` | List or create triggers. |
| `GET`, `PUT`, `PATCH` | `/api/admin/triggers/{id}/` | Read or edit a trigger, including `is_active`. |
| `GET`, `POST` | `/api/admin/templates/` | List or create channel templates. |
| `GET`, `PUT`, `PATCH` | `/api/admin/templates/{id}/` | Read or edit a template, including `is_enabled`. |
| `POST` | `/api/admin/templates/{id}/test-send/` | Currently returns `503 provider_not_configured` and explicitly confirms no message was sent. |

Trigger `key` values are unique lowercase event identifiers containing letters, digits, and underscores, beginning with a letter. To create the two demo triggers, an authenticated staff user can `POST` these JSON bodies to `/api/admin/triggers/`:

```json
{"key":"login","name":"Login","description":"User signs in on the website."}
{"key":"logout","name":"Logout","description":"User signs out of the website."}
```

List, retrieve, create, and update responses use the same trigger object shape: `id`, `key`, `name`, `description`, `is_active`, `created_at`, and `updated_at`. `key` and `name` are required on create; `description` is optional and `is_active` defaults to `true`.

No provider delivery is simulated. No event-submission endpoint exists yet; future event handling must derive the user from the authenticated request rather than accept a user ID from the body.

`GET /api/health/` is public and returns `{"status":"ok"}`.

## Data model

The database relationships and deletion behavior are documented in [architecture.md](architecture.md). Template variable mappings use flat JSON objects whose values are validated dotted field paths; provider response JSON is sanitized before ORM persistence.
