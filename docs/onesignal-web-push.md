# OneSignal browser Web Push setup

This integration sends browser Web Push only. Do not add Android or iOS platforms to the OneSignal app for this feature.

## OneSignal dashboard and domain

1. Create a OneSignal app and configure the **Web** platform only.
2. Choose the site setup and enter the exact frontend origin, including scheme, such as `https://your-project.vercel.app`. Add each production custom domain separately. OneSignal subscriptions are tied to an origin.
3. Configure the permission prompt in OneSignal. The browser app requests permission only after the signed-in user presses **Enable browser notifications**.
4. In the app's Keys & IDs settings, copy the App ID and REST API key. The App ID is public; the REST key is a backend secret.
5. Deploy the frontend service worker from the Vite public directory. It must be reachable at `https://your-origin/OneSignalSDKWorker.js` and same-origin with the website.

Deployed Web Push requires HTTPS. Browsers treat localhost as secure; use a separate OneSignal development app and its App ID locally. Do not reuse the production app for localhost.

## Environment

Backend (`backend/.env` or Render environment):

```dotenv
ONESIGNAL_APP_ID=your-onesignal-app-uuid
ONESIGNAL_REST_API_KEY=your-private-onesignal-rest-api-key
```

Frontend (`frontend/.env.local` or Vercel environment):

```dotenv
VITE_ONESIGNAL_APP_ID=your-onesignal-app-uuid
```

The frontend app ID must match the backend app ID. Never put `ONESIGNAL_REST_API_KEY` in a `VITE_` variable. Missing or invalid backend settings return not configured without making a provider request.

## Subscription and test-send behavior

After login, the browser SDK calls `OneSignal.login()` with the authenticated Django user's stable ID. The backend stores only the OneSignal subscription UUID, its authenticated owner, an active flag, and timestamps. Browser endpoints and push keys stay with OneSignal. The backend ignores any user ID supplied by the browser.

Users must be signed in before enabling push. Permission denial is shown with guidance to change browser site settings. **Disable browser notifications** opts the browser out and marks its subscription inactive. Django logout deactivates the current subscription before ending the session and unlinks the OneSignal external ID.

Create an enabled `web_push` template with `title` and `body`. The dispatcher sends those rendered fields only to active subscriptions owned by the authenticated recipient. Admin template test-send targets the administrator's own active browser subscriptions; sign into the website and enable push in that browser first.

The test-send response uses HTTP 202 only when OneSignal returns a message ID. This means OneSignal accepted the request for processing, not that a browser received or displayed it. Logs retain normalized status, provider message ID, HTTP status, and safe counts/error codes. This project has not verified live delivery.

## Official references

- [OneSignal Web SDK setup](https://documentation.onesignal.com/docs/en/web-sdk-setup)
- [OneSignal React and Next.js setup guidance](https://documentation.onesignal.com/docs/en/react-js-setup)
- [OneSignal Web SDK reference](https://documentation.onesignal.com/docs/en/web-sdk-reference)
- [OneSignal create-message REST API](https://documentation.onesignal.com/reference/create-message)
