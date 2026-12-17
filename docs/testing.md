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

WhatsApp Cloud API and Postmark/Brevo unit tests mock the HTTP transport and cover request payloads, recipient validation, provider selection, unconfigured credentials, provider errors, and timeouts. They do not contact external providers. Follow [whatsapp-sandbox.md](whatsapp-sandbox.md) or [email-provider-setup.md](email-provider-setup.md) to configure a real sandbox/sender before attempting a live send. External provider tests must not claim delivery unless a real configured sandbox/provider confirms it.
