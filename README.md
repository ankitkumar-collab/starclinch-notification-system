# StarClinch Notification Management System

A full-stack assessment project for managing and delivering website notifications. The implementation will use a Django API hosted on Render and a React + Vite website/admin panel hosted on Vercel.

## Scope

- Website events: Login and Logout.
- Channels for each event: WhatsApp Cloud API sandbox, transactional email, and browser-only Web Push.
- Admin dashboard: one row per trigger and one column per channel. Each trigger/channel template can be created, edited, enabled or disabled, and test-sent.
- User login and logout flows fire the matching notification event.
- Provider configuration is read from environment variables. Missing credentials must appear as not configured; local development must not claim delivery when no provider sends a message.

Android and iOS push are out of scope.

## Planned layout

```text
backend/   Django REST API, notification models, delivery services, and tests
frontend/  React + Vite user flows, admin dashboard, and browser push subscription
docs/      Architecture, API, and testing documentation
```

## Local development

Backend setup: create and activate a Python virtual environment, install `backend/requirements.txt`, copy `backend/.env.example` to `backend/.env`, export its values in your shell, then run migrations and `python manage.py runserver` from `backend/`. For example, in Bash:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env
set -a && source .env && set +a
.venv/bin/python manage.py migrate
.venv/bin/python manage.py runserver
```

Local development uses `development.sqlite3` if `DATABASE_URL` is empty; production requires PostgreSQL.

Frontend setup: run `npm install` and `npm run dev` from `frontend/`.
The admin and demo routes, template editing, and test-send workflow are described in [frontend setup](docs/frontend.md).

Create an administrator with `manage.py createsuperuser`, then use Django admin to create a regular demo account. Set the account's optional `phone_number` in international E.164 format to enable WhatsApp event delivery; email comes from its email field. Successful website login/logout dispatch the matching triggers. The React site signs users in with an HttpOnly session cookie and CSRF protection; it does not store an API token in browser storage. The session APIs and staff-only trigger/template APIs are documented in `docs/api.md`.

Do not put real credentials in source control. Copy placeholder values from the `.env.example` files into local `.env` files and set real values only in your local environment or deployment settings.

## Environment variables

Provider values are optional during local development. The app should show a clear not-configured state when a provider is unavailable.

| Variable | Purpose |
| --- | --- |
| `DJANGO_SECRET_KEY` | Django signing key |
| `DJANGO_DEBUG` | Enable local Django debug mode |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated Django hostnames |
| `DATABASE_URL` | PostgreSQL connection URL; required when debug is off |
| `CORS_ALLOWED_ORIGINS` | Comma-separated explicit browser origins, including scheme |
| `CSRF_TRUSTED_ORIGINS` | Optional comma-separated origins trusted by Django CSRF checks |
| `WHATSAPP_ACCESS_TOKEN` | WhatsApp Cloud API sandbox token |
| `PHONE_NUMBER_ID` | WhatsApp sandbox phone number ID |
| `EMAIL_PROVIDER` | Explicit email selection: `postmark` or `brevo`; blank means none selected |
| `POSTMARK_SERVER_TOKEN` | Postmark Server API token; used only when `EMAIL_PROVIDER=postmark` |
| `POSTMARK_FROM_EMAIL` | Postmark verified sender address; used only when `EMAIL_PROVIDER=postmark` |
| `BREVO_API_KEY` | Brevo API key; used only when `EMAIL_PROVIDER=brevo` |
| `BREVO_FROM_EMAIL` | Brevo verified sender address; used only when `EMAIL_PROVIDER=brevo` |
| `ONESIGNAL_APP_ID` | OneSignal Web Push app ID used by the backend sender |
| `ONESIGNAL_REST_API_KEY` | OneSignal REST API key; backend only, keep secret |
| `VITE_ONESIGNAL_APP_ID` | Public OneSignal app ID used by the browser Web SDK; must match `ONESIGNAL_APP_ID` |
No credentials are included in this repository. Never commit `.env` files, API tokens, or private keys.

### Transactional email provider selection

**Current selection: none by default.** Set `EMAIL_PROVIDER=postmark` or `EMAIL_PROVIDER=brevo` to select exactly one provider. The service reads only that provider's credential and verified sender settings. Missing selected-provider configuration returns `not_configured`; it never switches to the other provider automatically. See [email provider setup](docs/email-provider-setup.md) for sender verification and test-send instructions.

### Browser Web Push

Web Push uses the OneSignal Web SDK and OneSignal's REST API. The app stores only the OneSignal browser subscription ID with the signed-in user; endpoints and browser push keys stay with OneSignal. Configure the Web platform and the exact Vercel site origin in OneSignal. Android and iOS app platforms are not configured. See [OneSignal Web Push setup](docs/onesignal-web-push.md).

The Vercel deployment proxies `/api/*` to Render so the browser uses one origin for React and Django session/CSRF cookies. The CSRF bootstrap endpoint returns a masked token for the React client and also sets Django's CSRF cookie. Set `CSRF_TRUSTED_ORIGINS` and `CORS_ALLOWED_ORIGINS` to the exact Vercel origin; leave `CSRF_COOKIE_DOMAIN` blank. Do not set production `VITE_API_BASE_URL`, which would bypass the proxy.

The initial Django user model is `accounts.User`, based on Django's `AbstractUser`. This is set before generating the account migration so later account fields do not require changing the project user model.

## Deployment

- Backend: Django service on Render with PostgreSQL, WhiteNoise static serving, Gunicorn, and pre-deploy migrations.
- Frontend: Vite static app on Vercel with SPA rewrites.
- Follow [production deployment steps](docs/deployment.md) for environment variables, dashboard configuration, the Vercel API proxy, and checks. This repository is prepared for deployment; no live deployment is claimed.

## Assessment reference

The supplied assignment PDF defines the admin trigger/channel matrix, sandbox integrations, two-trigger minimum, browser-only push, deployment targets, and final walkthrough deliverable. Implementation decisions and setup steps will be recorded here as the project progresses.
