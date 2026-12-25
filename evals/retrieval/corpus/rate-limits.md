# Rate limits

## Default limits
Each account may send 600 requests per minute across all endpoints. Search endpoints have a stricter cap of 60 requests per minute because they are expensive to serve.

## Burst handling
Short spikes are absorbed by a token bucket that holds up to 100 extra requests. The bucket refills continuously, so a quiet period restores full burst capacity within a minute.

## 429 responses and retry
When a client exceeds its quota the API answers with HTTP 429 and a Retry-After header. Clients should wait for the indicated number of seconds and then retry using exponential backoff with jitter.

## Requesting higher limits
Customers who need more throughput can ask the support team for a limit increase. Include the endpoint, the expected peak traffic, and a business justification. Reviews take two business days.
