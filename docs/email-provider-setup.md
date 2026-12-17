# Transactional email provider setup

The application supports Postmark and Brevo for transactional email. Provider choice is explicit: set `EMAIL_PROVIDER` to exactly `postmark` or `brevo`. There is no automatic credential detection or provider fallback. If the selected provider's key or verified sender is missing, email remains `not_configured` and no request is made.

The service sends the rendered email `subject` and `body` from the database template as plain text. Postmark returns an email `MessageID`; Brevo returns a `messageId`. A successful API response is recorded as `accepted`, which means the provider accepted the request. Delivery is not confirmed by this service.

## Exact environment variables

| Variable | Required when | Description |
| --- | --- | --- |
| `EMAIL_PROVIDER` | Always to enable email | Exactly `postmark` or `brevo`. Blank/other values disable email. |
| `POSTMARK_SERVER_TOKEN` | `EMAIL_PROVIDER=postmark` | Postmark Server API token used in the `X-Postmark-Server-Token` header. |
| `POSTMARK_FROM_EMAIL` | `EMAIL_PROVIDER=postmark` | Sender address confirmed as a Postmark Sender Signature or covered by a verified domain. |
| `BREVO_API_KEY` | `EMAIL_PROVIDER=brevo` | Brevo API key used in the `api-key` header. |
| `BREVO_FROM_EMAIL` | `EMAIL_PROVIDER=brevo` | Brevo sender address registered and verified in the account. |

Set only the selected provider's credential and sender in the backend local `.env` or deployment secret configuration. The other provider is ignored even if its credentials exist. Never commit actual keys or `.env` files.

Example Postmark selection:

```dotenv
EMAIL_PROVIDER=postmark
POSTMARK_SERVER_TOKEN=replace-with-server-api-token
POSTMARK_FROM_EMAIL=notifications@example.com
```

Example Brevo selection:

```dotenv
EMAIL_PROVIDER=brevo
BREVO_API_KEY=replace-with-brevo-api-key
BREVO_FROM_EMAIL=notifications@example.com
```

## Postmark sender verification

1. Create or select a Postmark Server and open its **API Tokens** page. Copy its Server API Token into `POSTMARK_SERVER_TOKEN` (not an account token).
2. In Postmark, open **Sender Signatures** and add the sending address. Confirm the verification email sent to that address. Alternatively, verify the sending domain and configure its DNS records.
3. Set the exact confirmed address in `POSTMARK_FROM_EMAIL` and set `EMAIL_PROVIDER=postmark`.

Postmark requires a confirmed sender signature or verified domain for the `From` address. See Postmark's [sending API guide](https://postmarkapp.com/developer/user-guide/send-email-with-api) and [sender signature instructions](https://postmarkapp.com/developer/user-guide/managing-your-account/managing-sender-signatures).

## Brevo sender verification

1. In Brevo, activate transactional email if the account setup requires it. Create an API key under **SMTP & API > API Keys** and set `BREVO_API_KEY`.
2. Go to **Settings > Senders, Domains, IPs > Senders**, add a sender name and email, then complete the verification code sent to that address. If the domain is authenticated, Brevo may not require individual sender verification.
3. Authenticate your sending domain with the DNS records shown in Brevo, especially for production. Set the verified address in `BREVO_FROM_EMAIL` and set `EMAIL_PROVIDER=brevo`.

Brevo requires the sender to be registered and verified. See its [transactional send API guide](https://developers.brevo.com/docs/send-a-transactional-email), [sender setup guide](https://help.brevo.com/hc/en-us/articles/208836149-Create-a-new-sender-From-name-and-From-email), and [domain authentication guide](https://help.brevo.com/hc/en-us/articles/12163873383186-Authenticate-your-domain-with-Brevo-Brevo-code-DKIM-DMARC).

## Test send

After choosing a provider and configuring its credentials and sender, a staff user can test an Email template through `POST /api/admin/templates/{id}/test-send/` with:

```json
{
  "email": "recipient@example.com",
  "recipient_context": {},
  "event_context": {}
}
```

The recipient must be a real address you control. Template variables must resolve from the supplied test contexts or the authenticated staff user's safe user fields. The endpoint writes a sanitized notification log. It returns `202 accepted` if the provider accepts the request, without claiming device delivery. No test emails are sent by the automated test suite.
