# WhatsApp Cloud API sandbox setup

The WhatsApp provider sends approved template messages through Meta's official Cloud API. The service uses `POST /v27.0/{PHONE_NUMBER_ID}/messages` and bearer authentication. A successful API response means Meta accepted the message for processing; this application records `accepted`, not `delivered`. Delivery receipts are not wired into this assessment.

## Meta setup

1. Sign in to [Meta for Developers](https://developers.facebook.com/) and create an app with the WhatsApp use case. The official [Cloud API getting started guide](https://developers.facebook.com/docs/whatsapp/cloud-api/get-started) describes the current dashboard steps.
2. Open the app's **WhatsApp > API Setup** page. Choose or create a WhatsApp Business account and use the provided test phone number for sandbox requests.
3. Add the personal WhatsApp number that will receive messages to the **To** recipient list on API Setup, then complete Meta's verification prompt. A test number cannot send to arbitrary unregistered recipients.
4. Copy the test number's **Phone number ID** (not the displayed phone number) into `PHONE_NUMBER_ID`.
5. Generate an access token in API Setup and set it as `WHATSAPP_ACCESS_TOKEN`. Temporary dashboard tokens expire. For longer-lived development use, follow Meta's [system user token instructions](https://developers.facebook.com/docs/whatsapp/cloud-api/get-started#step-5-set-up-a-system-user-and-generate-a-permanent-access-token) and grant the WhatsApp messaging permissions. Keep the token in an ignored local `.env` file or deployment secret settings; never commit it.
6. Create a template in WhatsApp Manager under **Account tools > Message templates**. Select an appropriate category and language, add the body (and any supported text header or dynamic URL button), submit it, and wait until Meta marks it **Approved**. Copy its name, language code, and approved component structure into the WhatsApp template record in the admin API.
7. Set the two environment variables, restart Django, and invoke the dispatcher with an approved template and a registered recipient. Provider tests in this repository are mocked and do not send a message.

The recipient passed to the provider must be an international number with country code (for example `+15551234567`); the service strips formatting and sends digits to Meta. WhatsApp template text variables use sequential positional markers (`{{1}}`, `{{2}}`). Mappings are resolved by the renderer before dispatch. This service currently supports text body/header parameters and dynamic URL button parameters. Templates requiring media headers or other interactive parameter types fail validation before a request is sent.

## Configuration

| Variable | Meaning |
| --- | --- |
| `WHATSAPP_ACCESS_TOKEN` | Meta access token with `whatsapp_business_messaging` access for the selected WhatsApp Business account. |
| `PHONE_NUMBER_ID` | Cloud API phone number ID shown in the Meta API Setup panel. |

When either setting is absent or the phone number ID is invalid, the provider factory returns the existing `not_configured` provider and makes no HTTP request. Authentication errors (including expired/revoked tokens), rate limiting, connection errors, and request timeouts are represented as safe normalized failures. Raw provider error text, the token, and the destination number are not returned in provider metadata or logs.

## API shape used

The service posts an approved template message to Meta's [Cloud API messages endpoint](https://developers.facebook.com/docs/whatsapp/cloud-api/reference/messages). It sends the approved template name and language plus parameter components generated from the configured positional mappings. A `200` response with a message ID is recorded as provider-accepted; it does not prove that a recipient device received the message.
