# Parcelly API - Rate limits and error handling

## Limits
- Live: **20 requests per second** per account, burst of 40.
- Sandbox: 5 requests per second.
- `POST /v2/rates` counts double because it fans out to carriers.

Exceeding the limit returns `429 rate_limited` with a `Retry-After` header (seconds). Clients should honour `Retry-After` and use exponential backoff with jitter. Batch creation via `POST /v2/batches` (up to 500 shipments) avoids rate limits for bulk label purchases, e.g. end-of-day fulfilment runs.

## Timeouts
Carrier calls can take up to 25 seconds at peak (Black Friday, Cyber Monday). Set client timeouts to at least 30 seconds for `/rates` and `/labels`. If a label request times out client-side, do **not** blindly retry: send an `Idempotency-Key` header so a retry returns the original label instead of buying a second one.

## 5xx errors
`502 carrier_unavailable` means the carrier API is down; the status page lists incidents. Retry later or fall back to another carrier.

## Error object
All errors return `{ "error": { "code": "...", "message": "...", "request_id": "req_..." } }`. Always include `request_id` when contacting support.
