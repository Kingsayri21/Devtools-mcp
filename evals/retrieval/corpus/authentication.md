# Authentication

## API keys
Every server-to-server integration authenticates with a long-lived API key sent in the `X-Api-Key` header. Keys are created in the dashboard under Developer settings and are shown only once. Rotate a key by creating its replacement first, deploying it, and then deleting the old key.

## OAuth tokens
Applications acting on behalf of a person use OAuth 2.0 with the authorization code flow. The client redirects the person to the consent screen, receives a code, and exchanges it for an access token and a refresh token.

## Token expiry and refresh
Access tokens last 60 minutes. Before one lapses the client should trade its refresh token for a fresh access token. A request made with a lapsed token returns HTTP 401 and the person has to sign in again.

## Revoking access
An administrator can revoke any token or key immediately from the security page. Revocation takes effect within one minute and every session using that credential is closed.
