# Frontend setup and workflow

The Vite app provides three routes:

- `/admin/login`: administrator session login. The API and page both require staff access for dashboard operations.
- `/admin/notifications`: trigger-by-channel table. Admins can add/edit triggers; each channel cell loads backend state and supports template create, edit, enable/disable, and test-send.
- `/demo`: website user login/logout flow and browser push subscription controls.

`frontend/vercel.json` rewrites direct route requests to the Vite app entry point so refreshing these paths on Vercel continues to work.

## Run locally

Start Django first, with CORS allowing `http://localhost:5173` and the database migrated. In a second terminal:

```bash
cd frontend
npm install
cp -n .env.example .env.local
npm run dev
```

Open the Vite URL printed by the dev server. `VITE_API_BASE_URL` defaults to `http://localhost:8000`. Set `VITE_ONESIGNAL_APP_ID` only when configuring browser push; this public app ID is not a secret. Never put provider API keys in Vite environment variables.

Use a Django staff account at `/admin/login`. Template and trigger requests use the authenticated Django session and CSRF cookie. Trigger rows are loaded from `/api/admin/triggers/`; use **Add trigger** to create Login, Logout, or other supported event rows.

## Template editing and test-send

Email templates use a subject and body. Web Push templates use a title and body. Variable mappings are JSON objects whose keys must match the template placeholders and whose values are safe dotted paths, for example `{"first_name":"user.first_name"}`.

For WhatsApp, enter the approved provider structure returned by Meta, including the template name, language, category, `APPROVED` status, and components. Example:

```json
{
  "name": "login_welcome",
  "language": "en_US",
  "category": "UTILITY",
  "status": "APPROVED",
  "components": [{"type": "BODY", "text": "Welcome back, {{1}}"}]
}
```

Test-send asks for a phone number for WhatsApp or email address for Email. Web Push targets the active browser subscription attached to the administrator's account. A success notice is shown only after the backend returns provider acceptance; that response does not confirm delivery. Provider failures, not-configured states, and validation errors are shown as errors.
