# ADR 0024: Server sessions instead of a client-chosen user id

## Status

Accepted.

## Context

Search tenancy and rate limits key off `CurrentUser`. That user was whatever
UUID the browser put in `X-User-Id` or `cf_user_id`. A participant could send
another participant's id. OAuth is a larger product than this monolith needs.

## Decision

1. **KEEP** an httpOnly `cf_session` cookie. `POST /api/v1/sessions` checks the
   seeded password and stores only the SHA-256 of the token.
2. **Stop** accepting `X-User-Id` and `cf_user_id` on the product path.
3. Handlers still depend on `CurrentUser`.
4. Seeded development users share the password `dev`. The sign-in switcher
   calls the session endpoint; it does not write the user id into a cookie.
5. `AUTH_ALLOW_USER_HEADER=true` restores the header for existing load
   experiments. The default is false.
6. Do **not** add JWT, OAuth, or a password-reset flow in this slice.

## Alternatives

| Option | Why not |
|---|---|
| Keep the header | Tenancy and budgets are optional |
| JWT in local storage | The script that stores it can also read it |
| External identity provider | New system before the hole is closed |

## Related

ADR 0015 (search tenancy), ADR 0020 (rate limits), ADR 0001 (modular monolith).
