# Production deployment preparation

This repository is configured for a Django API on Render and a React/Vite static site on Vercel. These instructions prepare the projects; they do not mean either service has been deployed or verified.

## Domain and browser-session setup

Use two custom domains under the same registered parent domain, for example:

- Frontend: `https://app.example.com` on Vercel.
- API: `https://api.example.com` on Render.

This matters for the current Django session login. The browser sends credentialed API requests, and Django's readable CSRF cookie must be available to both subdomains. Configure `CSRF_COOKIE_DOMAIN=.example.com`; the session cookie remains scoped to the API host. Using unrelated default hosts such as `*.vercel.app` and `*.onrender.com` can be blocked by browsers' third-party-cookie protections and cannot share a CSRF cookie domain reliably.

Use only the exact frontend origin in CORS and CSRF settings. Do not add a wildcard or a trailing slash. Add preview origins only if you intentionally want that preview to access the production API; production Web Push also requires the exact site origin to be configured in OneSignal.

## Render deployment

The root `render.yaml` defines a Python web service rooted at `backend/`, production static collection, a pre-deploy migration command, Gunicorn startup, and the public health check. It intentionally does not create a PostgreSQL database, so applying the blueprint will not provision a database or choose a database plan without your decision.

### 1. Create PostgreSQL

1. In Render Dashboard, choose **New → PostgreSQL**.
2. Select a region and database plan. Keep the database and web service in the same region.
3. Create the database, then copy its **Internal Database URL** for the web service environment. Do not put it in Git or a Vercel variable.

### 2. Create the API from the Blueprint

1. Push this repository to the Git host connected to Render.
2. In Render, choose **New → Blueprint Instance** and connect the repository containing `render.yaml`.
3. Review the `starclinch-notification-api` web service and apply the Blueprint. Set its environment values when prompted for the `sync: false` entries.
4. Select a Render web-service plan that supports a **Pre-Deploy Command**. Render runs `python manage.py migrate --noinput` there before releasing the new service version; the build command does not mutate the database.
5. In the service's **Environment** page, set:

   - `DATABASE_URL`: the PostgreSQL **Internal Database URL** copied above.
   - `DJANGO_ALLOWED_HOSTS`: the actual API hostname(s), with no scheme, e.g. `api.example.com,starclinch-notification-api.onrender.com`.
   - `CORS_ALLOWED_ORIGINS`: `https://app.example.com`.
   - `CSRF_TRUSTED_ORIGINS`: `https://app.example.com`.
   - `CSRF_COOKIE_DOMAIN`: `.example.com`.
   - Confirm `DJANGO_DEBUG=false` and use the generated `DJANGO_SECRET_KEY` value.

6. Add `api.example.com` under **Settings → Custom Domains** for the Render service and follow Render's DNS instructions. Wait for its TLS certificate before using the domain.
7. Confirm **Health Check Path** is `/api/health/`, then deploy. The blueprint uses:

   ```sh
   pip install -r requirements.txt && python manage.py collectstatic --noinput
   python manage.py migrate --noinput
   python -m gunicorn config.wsgi:application --bind 0.0.0.0:$PORT
   ```

   These are the build, pre-deploy, and start commands, respectively. Render supplies `PORT`; do not hardcode or add a separate `PORT` value.

8. After deployment, open Render's **Shell** for the service and run `python manage.py createsuperuser` to create the dashboard administrator. If Shell is unavailable on your selected plan, use a one-off command mechanism supported by that plan before opening the admin UI.

### Migration note

The OneSignal migration `push.0002_onesignal_subscriptions` removes the earlier VAPID endpoint/key columns and deletes legacy VAPID subscription rows because those rows cannot be converted to OneSignal IDs. A fresh Render database has no such subscriptions. If pointing deployment at an existing database, back it up and review that migration before allowing the pre-deploy command to run.

### Backend environment variables

| Variable | Required | Value / purpose |
| --- | --- | --- |
| `DJANGO_SECRET_KEY` | Yes | Signing key. The Blueprint asks Render to generate a value. Keep it private; rotating it invalidates sessions. |
| `DJANGO_DEBUG` | Yes | Set to `false`. |
| `DJANGO_ALLOWED_HOSTS` | Yes | Comma-separated hostnames only; include the Render hostname and API custom domain. |
| `DATABASE_URL` | Yes | Render PostgreSQL Internal Database URL. |
| `CORS_ALLOWED_ORIGINS` | Yes | Exact frontend origin(s), including `https://`; no wildcard. |
| `CSRF_TRUSTED_ORIGINS` | Yes | Exact origins allowed to submit session-authenticated requests; use the same frontend origin. |
| `CSRF_COOKIE_DOMAIN` | Yes for sibling subdomains | Shared parent domain with a leading dot, e.g. `.example.com`; blank for local development. |
| `WHATSAPP_ACCESS_TOKEN` | Optional | Meta WhatsApp Cloud API sandbox token. |
| `PHONE_NUMBER_ID` | Optional | Meta sandbox phone-number ID. |
| `EMAIL_PROVIDER` | Optional | Explicitly `postmark` or `brevo`; unset means email is not configured. |
| `POSTMARK_SERVER_TOKEN` | Optional | Postmark server token when Postmark is selected. |
| `POSTMARK_FROM_EMAIL` | Optional | Verified Postmark sender. |
| `BREVO_API_KEY` | Optional | Brevo API key when Brevo is selected. |
| `BREVO_FROM_EMAIL` | Optional | Verified Brevo sender. |
| `ONESIGNAL_APP_ID` | Optional | OneSignal Web App ID. Must match the frontend value. |
| `ONESIGNAL_REST_API_KEY` | Optional | Private OneSignal REST key; backend only. |

Optional provider credentials may be added later in Render's Environment page. Without them, the backend returns a not-configured result instead of claiming a send. `PORT` is supplied by Render, not configured manually.

## Vercel deployment

1. In Vercel Dashboard, choose **Add New → Project** and import the same repository.
2. Set **Root Directory** to `frontend`. Choose Vite if prompted. Confirm:

   - Install command: `npm ci`
   - Build command: `npm run build`
   - Output directory: `dist`

3. Add these **Production** environment variables before the production build:

   - `VITE_API_BASE_URL=https://api.example.com`
   - `VITE_ONESIGNAL_APP_ID=<the public OneSignal Web App ID>`

   Vite embeds `VITE_` variables at build time. Redeploy after changing them. Never set provider REST keys or Django secrets on Vercel.

4. Add `app.example.com` under **Settings → Domains** and follow the DNS instructions. Keep it on the same parent domain as the API custom domain.
5. Deploy from the production branch. `frontend/vercel.json` sends SPA route requests to `index.html`, so `/admin/login`, `/admin/notifications`, and `/demo` support direct navigation and refresh.

### Local production-build commands

From the repository root:

```sh
cd backend
python -m pip install -r requirements.txt
python manage.py check --deploy
python manage.py collectstatic --noinput
python -m gunicorn config.wsgi:application --bind 127.0.0.1:8000
```

Set production-like environment values before `check --deploy`; that command intentionally reports insecure or missing production settings. To check the frontend build:

```sh
cd frontend
npm ci
npm run build
```

## OneSignal origin setup

In OneSignal, configure the **Web** platform only. Add the final Vercel frontend origin exactly as deployed, such as `https://app.example.com`; do not use the API origin. Confirm `https://app.example.com/OneSignalSDKWorker.js` returns the worker script. The production frontend App ID must equal `ONESIGNAL_APP_ID` on Render and `VITE_ONESIGNAL_APP_ID` on Vercel. Browser permission and HTTPS are required. Keep Android/iOS platforms disabled. See [OneSignal Web Push setup](onesignal-web-push.md).

## After deployment

Check `https://api.example.com/api/health/` returns `{"status":"ok"}`. Then test the Vercel UI, session login, admin API, CORS/CSRF, and push subscription in the browser console. Provider test-send requires real sandbox credentials and still reports acceptance rather than confirmed delivery. Deployment is not complete until the services have actually been deployed and these checks are run against the live URLs.
