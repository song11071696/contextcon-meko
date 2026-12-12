# Parcelly API - Webhooks

Parcelly sends webhook events (`label.created`, `tracking.updated`, `shipment.delivered`, `shipment.exception`) as HTTPS POST requests with a JSON body.

## Verifying signatures
Each webhook carries a `Parcelly-Signature` header: `t=<timestamp>,v1=<hex hmac>`. Compute HMAC-SHA256 using your **webhook signing secret** (whsec_..., not your API key) over `t + "." + raw_body`.

The most common reason verification fails: the merchant's framework parses the JSON body before the signature is computed (for example Express `express.json()` or a Django middleware), then re-serialises it. Re-serialised JSON differs byte-for-byte from what we signed (whitespace, key order, unicode escaping), so the HMAC never matches. Fix: compute the HMAC over the **raw request bytes**. In Express use `express.raw({type: 'application/json'})` on the webhook route; in Flask use `request.get_data()`; in Django use `request.body`.

A second cause is using the signing secret of another endpoint. Every endpoint has its own `whsec_` secret.

## Delivery and retries
We expect a 2xx response within **10 seconds**. Anything else is retried with exponential backoff for up to **3 days** (about 15 attempts). Events can therefore arrive out of order or more than once; deduplicate on `event.id`.

## Automatic disabling
If an endpoint returns `410 Gone`, it is disabled immediately. If it fails continuously for 3 days, it is disabled and the account owner gets an email. Re-enable from Dashboard > Developers > Webhooks and use "Resend" to replay missed events (up to 30 days).

## Source IPs
Webhooks are sent from the IP ranges listed at `https://api.parcelly.io/ips` (US region). Merchants with firewalls must allowlist them.

## Testing
`parcelly webhooks trigger shipment.delivered` from the CLI sends a signed test event to sandbox endpoints.
