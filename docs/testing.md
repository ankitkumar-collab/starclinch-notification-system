# Testing and checks

The backend test suite covers the health endpoint, environment validation, trigger/template relationships and constraints, variable mapping validation, notification log sanitization and deletion behavior, and Web Push subscription validation.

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

Additional tests are needed for future API permissions, provider error handling, and frontend login/logout and admin flows. External provider tests must not claim delivery unless a real configured sandbox/provider confirms it.
