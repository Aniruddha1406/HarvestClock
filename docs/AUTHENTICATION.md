# Authentication setup

Private API calls use a signed access JWT. The React app keeps it in memory and restores the session with an HttpOnly cookie. Access lasts 10 minutes by default. Refresh sessions expire seven days after sign-in and rotate on each refresh. The server stores a digest of each refresh secret and revokes a session on logout or when it detects reuse of the immediately preceding secret. Browsers with Web Locks serialize session requests across tabs. If simultaneous requests race in a browser without Web Locks, the user may need to sign in again.

## HTTP interface

All auth routes are under `/api/v1/auth`. Send `email` and `password` to `POST /register` or `POST /login`. Both return `access_token` and `user` and set the refresh cookie. `POST /refresh` uses the cookie and returns the same response shape. `POST /logout` clears the cookie after revoking the session. `GET /me` returns the account ID and email for a valid Bearer token.

`GET /api/v1/farms` lists the authenticated account's farms. Protected calls return 401 for missing or invalid sessions. Requested farms and plans that the account cannot access return 404. Auth POSTs require browser credentials and the `X-HarvestClock-CSRF: 1` header from an allowed Origin.

## Configuration

| Variable | Setting |
| --- | --- |
| `JWT_SIGNING_SECRET` | Required in the backend. Generate at least 32 random bytes and inject the encoded value through the backend secret configuration. Use the same value across API instances. Changing it invalidates existing access JWTs. |
| `JWT_ISSUER`, `JWT_AUDIENCE` | Defaults are `harvestclock` and `harvestclock-web`. Use consistent, environment-specific values across API instances. |
| `JWT_ACCESS_SECONDS` | Defaults to `600`, accepts `1` through `900`. |
| `AUTH_COOKIE_SECURE` | Defaults to `true`. Set `false` only for loopback HTTP development. |
| `AUTH_COOKIE_SAMESITE` | Defaults to `lax`. `none` requires Secure and HTTPS. |
| `CORS_ORIGINS` | Exact comma-separated frontend origins, including scheme and any port. No wildcard or path. Falls back to `FRONTEND_ORIGIN` when unset. |
| `VITE_API_BASE_URL` | Public HTTPS API origin in Amplify, without a path. Keep signing settings out of every `VITE_` variable. |
| `HARVESTCLOCK_REPOSITORY`, `HARVESTCLOCK_TABLE`, `AWS_REGION` | Use the existing DynamoDB backend and runtime role with read, write, query and conditional update permissions on the table. SQLite remains available locally. |

For local HTTP, use the same hostname on both ports, such as `http://localhost:5173` and `http://localhost:8000`, and set `AUTH_COOKIE_SECURE=false`. Private routes fail closed when no valid signing secret is configured. Explore Demo Farm uses fixtures and local demo edits.

## Amplify and API deployment

Configure the real frontend origin on the backend and set the API origin in Amplify. Prefer HTTPS sibling custom domains under one site, for example `app.example.com` and `api.example.com`. They can use `SameSite=Lax` with credentialed CORS. Auth POST requests require both an allowed Origin and a custom header, which triggers CORS preflight for a separate frontend origin. Private resource calls use an Authorization header. Disable caching of authenticated responses at any proxy or CDN.

With default Amplify and backend domains on separate sites, `SameSite=None; Secure` may work when the browser allows third-party cookies. Check sign-in, hard reload, refresh, and logout on the real hosts in the browsers you support. Review edge rate limits for registration and login, secret management, and session retention before deployment. Expiry is enforced by the application. Expired session records can be purged separately under the deployment's retention policy.

## Existing farms

Ownerless farm profiles remain stored and are inaccessible through the private API. The embedded demo and seed record `wb-01` must stay separate from private accounts. For a legitimate legacy farm, take a backup and inspect its profile and associated records in the target environment. Verify ownership through an independent administrative process and look up the registered account's server-generated ID.

For DynamoDB, use a reviewed, operator-run transaction that conditionally sets `owner_id` in the JSON payload of `FARM#<farm_id>` / `FARM`, and creates its `OWNER#<account_id>` / `FARM#<farm_id>` index record. Compare the original profile payload in the condition and require the index item to be absent. Use a single SQLite transaction for the analogous `farm` and `owned_farm` records if migrating a local database. Leave child records and their identifiers intact. Verify access with the intended account and verify another account receives 404. Record the assignment in the operator audit trail.
