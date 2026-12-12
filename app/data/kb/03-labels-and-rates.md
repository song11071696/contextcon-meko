# Parcelly API - Rates and labels

## Rate quotes
`POST /v2/rates` returns carrier quotes for a parcel. The quoted price depends on the **billable weight**, which is the greater of actual weight and **dimensional weight** = (length x width x height in cm) / 5000 (kg). When a merchant says "the label cost more than the quote" or "the price jumped after purchase", the usual cause is that dimensions were omitted at quote time (we then assume a 1 kg actual-weight parcel) but the carrier measured the box and billed dimensional weight. Always send `length`, `width`, `height` with the quote. Carrier adjustments appear as `adjustment` line items on the invoice 3-10 days later.

## Buying a label
`POST /v2/labels` with a `rate_id` purchases a label. A `rate_id` expires **15 minutes** after the quote; buying with an expired rate returns `409 rate_expired` - request a new quote.

## Label formats
`label_format` can be `PDF` (default, 4x6 in), `PNG`, or `ZPL` (for Zebra thermal printers). PDF labels printed on A4/Letter paper are scaled; use "actual size" in the print dialog.

## Voiding labels
Unused labels can be voided with `POST /v2/labels/{id}/void`. USPS labels can be voided for **30 days**; UPS and FedEx labels only within **24 hours** of creation. A voided label is refunded to the account balance after the carrier confirms non-use (USPS: up to 15 days).

## Returns
Pass `is_return: true` to generate a return label. Return labels are only billed when scanned by the carrier ("pay on use").
