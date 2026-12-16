# Testing and checks

The initial scaffold does not contain business behavior or a feature test suite.

## Local checks

Backend, from `backend/` after setting local environment values (for example, `set -a && source .env && set +a`):

```bash
python -m pip install -r requirements.txt
python manage.py check
python manage.py test
```

Frontend, from `frontend/`:

```bash
npm install
npm run build
```

Feature tests should be added alongside future models, API permissions and validation, provider error handling, and frontend login/logout and admin flows. External provider tests must not claim delivery unless a real configured sandbox/provider confirms it.
