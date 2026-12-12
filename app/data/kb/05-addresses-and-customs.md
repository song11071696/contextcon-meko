# Parcelly API - Addresses and international shipping

## Address validation
`POST /v2/addresses/validate` normalises an address and returns `deliverable`, `undeliverable`, or `ambiguous`. Ambiguous results usually mean a missing apartment/unit number; the response suggests candidates.

## P.O. boxes
UPS and FedEx do not deliver to P.O. boxes. Creating a UPS or FedEx label to a P.O. box returns `422 po_box_not_supported`. Use USPS (including Priority Mail Express) or ask the customer for a street address.

## International shipments
International labels require a `customs` object with item descriptions, HS codes, quantities, values and origin country. Shipments under 2 kg and under USD 400 can use the simplified CN22 declaration; larger ones need CN23. Missing HS codes cause `422 customs_incomplete`. EU destinations additionally need the recipient phone number and, for B2C shipments under EUR 150, the merchant's IOSS number in `customs.ioss_number`; without it the recipient pays VAT on delivery and many refuse the parcel.

## Residential surcharge
Carriers add a residential surcharge when the destination is a home. Set `residential: true` at quote time so the quote includes it.
