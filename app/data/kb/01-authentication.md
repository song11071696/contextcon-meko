# Parcelly API - Authentication and API keys

Parcelly is a shipping-label and tracking API used by e-commerce merchants. Every request is authenticated with an API key sent as `Authorization: Bearer pk_live_...` (production) or `pk_test_...` (sandbox).

## Key types
- **Live keys** (`pk_live_`) only work against `https://api.parcelly.io`. They create real, billable labels.
- **Test keys** (`pk_test_`) only work against `https://sandbox.parcelly.io`. Labels are watermarked "SAMPLE" and are never billed.
- Sending a test key to the live host (or a live key to sandbox) returns `401 invalid_api_key` with `detail: "key environment mismatch"`. This is the most common cause of 401 errors right after a merchant "goes live".

## Key rotation
Keys can be rotated from Dashboard > Developers > API keys. When a key is rotated, the old key keeps working for a **24 hour grace period**, then returns `401 key_revoked`. If a merchant reports that everything broke "suddenly, a day after" someone touched the dashboard, check the audit log for a rotation event and ask them to deploy the new key everywhere (including background workers and cron jobs, which are often forgotten).

## Signed requests (HMAC)
Enterprise accounts may enable signed requests. The client sends `X-Parcelly-Timestamp` (unix seconds) and `X-Parcelly-Signature` = HMAC-SHA256(secret, timestamp + "." + body). Requests whose timestamp is more than **300 seconds** away from Parcelly server time are rejected with `401 signature_expired`. The usual root cause is clock drift on the merchant's server: fix by enabling NTP (`timedatectl set-ntp true`) or using the `Date` header from our response to compute an offset.

## Scopes
Restricted keys can be limited to scopes (`labels:write`, `tracking:read`, `webhooks:manage`). A restricted key calling an endpoint outside its scope gets `403 insufficient_scope`, not 401. Ask the merchant to add the missing scope or use an unrestricted key.

## Troubleshooting checklist for 401/403
1. Read the `code` field: `invalid_api_key`, `key_revoked`, `signature_expired`, or `insufficient_scope`.
2. Confirm host and key prefix match (live/live, test/sandbox).
3. Check audit log for rotations in the last 48 hours.
4. For HMAC accounts, compare server clock with `Date` header.
