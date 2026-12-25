# Webhooks

## Registering an endpoint
Add an HTTPS URL in the dashboard under Webhooks and choose the event types to receive. The endpoint must answer with a 2xx status within five seconds.

## Signature verification
Each delivery carries an HMAC-SHA256 signature in the `X-Signature` header, computed with your signing secret. Recompute the digest over the raw request body and compare in constant time before trusting the payload.

## Retries and delivery guarantees
Failed deliveries are attempted again up to eight times over 24 hours with growing delays. Delivery is at least once, so handlers must be idempotent and may see duplicates.

## Event types
Events include invoice.paid, invoice.failed, customer.created and subscription.cancelled. Subscribe only to the ones you need to keep traffic low.
