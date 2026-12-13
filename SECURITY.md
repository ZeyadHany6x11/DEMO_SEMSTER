# Security and data boundaries

## Student records

The included student profiles, IDs, grades, and GPAs are synthetic test data. Do not load real student records into this prototype or commit real student information, passwords, API keys, or session tokens.

The assistant may summarize records stored in this project's academic database. Its prerequisite checks are informational comparisons only; they are not registration approval, graduation approval, or an official university decision.

## Student sessions

Successful student login issues a random server-side session token in the `semster_session` cookie. The cookie is `HttpOnly`, `SameSite=Lax`, scoped to `/`, and expires after eight hours. The token is not returned in the login response or stored in browser local storage. Sessions are held in memory and are cleared when the backend restarts; students must sign in again.

HTTPS deployments must keep `SEMSTER_SECURE_COOKIES=1` (the default). Set `SEMSTER_SECURE_COOKIES=0` only for local HTTP development. The development CORS allowlist should contain only the exact local origins in use; credentialed CORS must not use `*`.

## Request limits

The project applies an in-process limit of five login attempts per IP-and-username per ten minutes and 30 chat messages per student per minute (guest chats are limited by IP). These are local abuse controls and do not change any model-provider quota. The configured APInex free tier currently states 15 requests per minute per account, shared across that account's API keys; plan limits are controlled by APInex. Agentic questions can use multiple provider requests. A provider `429` response includes a `Retry-After` header; wait for the provider's window to reset before trying again.

These in-memory project limits reset when the backend restarts and are not a substitute for a distributed limiter in a multi-worker deployment.

## Operations and logs

Chat history is stored in the local SQLite database configured by `SEMSTER_CHAT_DB`. The routing/latency log stores route, basis, duration, source count, language, message length, and a one-way owner hash; it does not store the question text. The CSV and latency endpoints are restricted to loopback requests or a request with the configured `SEMSTER_ADMIN_TOKEN`.

Keep `.env` files out of shared archives and version control. Before deployment, use HTTPS, secure cookies, an explicit CORS allowlist, and a deployment-grade shared session store and limiter.
