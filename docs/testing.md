# Testing and checks

The backend test suite covers the health endpoint, environment validation, trigger/template API permissions and validation, notification log sanitization and relationships, Web Push subscription validation, and dispatcher rendering/failure isolation using mocked provider services.

## Local checks

Backend, from `backend/` after setting local environment values (for example, `set -a && source .env && set +a`):

```bash
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py check
python manage.py test
```

Frontend, from `frontend/`:

```bash
npm install
npm run build
```

WhatsApp, Postmark/Brevo, and OneSignal unit tests mock the HTTP transport and cover request payloads, recipient/subscription validation, provider selection, unconfigured credentials, provider errors, and timeouts. They do not contact external providers. Follow [whatsapp-sandbox.md](whatsapp-sandbox.md), [email-provider-setup.md](email-provider-setup.md), or [onesignal-web-push.md](onesignal-web-push.md) to configure a real provider before attempting a live send. External provider tests must not claim delivery unless a real configured provider confirms it.
