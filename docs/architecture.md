# Architecture

## Initial structure

- `backend/`: Django project with local SQLite development storage and PostgreSQL selected through `DATABASE_URL`. Django is the API host and is intended for Render deployment.
- `frontend/`: React application bundled by Vite. The frontend is intended for Vercel deployment.
- `docs/`: implementation notes for architecture, API contracts, and verification.

## Planned responsibilities

The browser app will handle website user flows, the administrator interface, and browser Web Push subscription. Django will own authentication-facing event intake, trigger/template configuration, permission checks, provider configuration, and delivery status. Provider adapters are planned for WhatsApp Cloud API sandbox, transactional email, and browser-only Web Push.

## Database relationships

- A `Trigger` has many `NotificationTemplate` rows. A unique database constraint on `(trigger, channel)` permits one WhatsApp, Email, and Web Push template per trigger.
- A `NotificationLog` belongs to a trigger and may reference its template and user. Deleting a trigger is protected while history exists; deleting a template or user preserves history and clears that optional reference.
- A `PushSubscription` belongs to a user and stores the OneSignal subscription UUID, active state, and timestamps. Browser endpoints and push keys remain with OneSignal.

Template variable mappings are JSON objects from a simple placeholder name to a dotted context path, such as `{"first_name": "user.first_name"}`. Expressions, nested mapping values, and paths to passwords or credentials are rejected. Provider response logs remove credential and recipient fields and redact common bearer-token, email, and phone patterns before persistence.

Successful website login and logout call a small auth-event adapter with the authenticated user. Login dispatches after the session is established; logout dispatches before session invalidation so browser push can still target its active subscription, then deactivates the current subscription. The dispatcher finds the active trigger, renders controlled user/recipient/event mappings, attempts enabled channels independently, skips missing or disabled templates, and creates a separate log per attempted channel. A provider service interface keeps HTTP outside the dispatcher. WhatsApp selects a Meta Cloud API adapter, Email selects only the explicitly configured Postmark or Brevo adapter, and Web Push targets OneSignal subscriptions associated with the recipient. Provider acceptance is recorded as acceptance, never as confirmed delivery. Rendered bodies and recipient context are not written to logs. Android and iOS push are out of scope.

## Environment configuration

Local environment variable names are listed in `backend/.env.example` and `frontend/.env.example`. Their values are placeholders. Real credentials must be stored in local ignored `.env` files or deployment environment settings, never in Git.
