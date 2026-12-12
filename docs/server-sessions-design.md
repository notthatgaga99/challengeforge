# Server sessions

**Status:** KEEP — httpOnly cookie, token hash in Postgres  
**ADR:** `docs/adr/0024-server-sessions.md`

## 1. Problem

The subject of every authorization check was chosen by the client.

## 2. Decision

1. `users.password_hash` is a stdlib scrypt string. Seeded users use `dev`.
2. `sessions` stores `token_hash`, `user_id`, and `expires_at` (7 days).
3. `POST /api/v1/sessions` sets `cf_session` (`HttpOnly`, `SameSite=Lax`).
4. `DELETE /api/v1/sessions` revokes the hash and clears the cookie.
5. `get_current_user` loads the user from that cookie. A present but unknown
   or expired token is rejected. A request header does not override it.
6. `AUTH_ALLOW_USER_HEADER` is the only way `X-User-Id` still works, and it
   is for load experiments that already send that header.

## 3. Non-goals

Account registration, email verification, refresh rotation, SSO.
