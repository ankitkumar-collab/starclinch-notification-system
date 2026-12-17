# Testing and checks

The backend test suite covers the health endpoint, environment validation, trigger/template API permissions and validation, notification log sanitization and relationships, Web Push subscription validation, dispatcher rendering/failure isolation, and login/logout integration using mocked WhatsApp, Email, and OneSignal services.

## Complete local backend run

Run from the repository root. Provider credentials can remain placeholders; automated provider and auth-event tests mock outbound calls.

```bash
python3 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements.txt
cp -n backend/.env.example backend/.env
cd backend
set -a
source .env
set +a
.venv/bin/python manage.py migrate
.venv/bin/python manage.py check
.venv/bin/python manage.py test
```

Set `DJANGO_SECRET_KEY`, database, hosts, and CORS values in `backend/.env` for your local environment before starting the server. To try end-to-end channel sends, create the Login and Logout triggers if absent, configure templates, set the user's optional `phone_number` in Django admin, and add provider credentials. Those manual sends contact external services; the automated suite does not.

Frontend, from `frontend/`:

```bash
npm install
npm run build
```

WhatsApp, Postmark/Brevo, and OneSignal unit tests mock the HTTP transport and cover request payloads, recipient/subscription validation, provider selection, unconfigured credentials, provider errors, and timeouts. They do not contact external providers. Follow [whatsapp-sandbox.md](whatsapp-sandbox.md), [email-provider-setup.md](email-provider-setup.md), or [onesignal-web-push.md](onesignal-web-push.md) to configure a real provider before attempting a live send. External provider tests must not claim delivery unless a real configured provider confirms it.

## Assessment backend coverage

- Django REST Framework backend, environment-based PostgreSQL configuration, production-safe settings, health check, and Render deployment guidance are present.
- Trigger and template APIs enforce staff access; templates support one row per trigger/channel, enabled state, validated variable mappings, and test-send.
- Login and logout website flows dispatch their matching triggers for the authenticated user. Every enabled channel is attempted independently and logged; disabled or missing templates are skipped.
- WhatsApp Cloud API, the explicitly selected Postmark or Brevo email provider, and OneSignal browser Web Push have provider adapters. Web Push is browser-only; Android and iOS are excluded.
- Automated provider and auth-event tests use mocks. Real provider credentials, dashboard configuration, live delivery, Render deployment, and Vercel deployment still require manual setup and verification.
