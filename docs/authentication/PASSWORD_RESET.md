# Password Reset

The backend creates the token **and** emails the link. The browser never receives the uid or token from the API.

## Flow

1. `POST /api/auth/request-password-reset/` `{ "email": "..." }` (public). Always returns `200` with the same `detail`, whether or not the account exists. If it does, the backend emails `FRONTEND_URL/auth/reset-password?uid=..&token=..` to the account's address in the background.
2. The user opens the link and enters a new password.
3. `POST /api/auth/confirm-password-reset/` `{ "uid", "token", "new_password" }` (public). Returns `200` and deletes the user's auth tokens, or `400` for an invalid or expired link or a weak password.

## Rules

- Never return or log the uid/token or the link.
- Reset tokens use their own generator (`password_reset_tokens` in `apps/accounts/services.py`), so email verification tokens are rejected.
- A token works once (the password hash changes) and expires after `PASSWORD_RESET_TIMEOUT` (Django default: 3 days).
- Requests are limited to 3 per email and 50 per address per hour; confirms to 50 per address.

## Configuration (backend)

- `FRONTEND_URL`: where the link points (defaults to `https://ocasia.live` when `DEBUG` is off).
- One working email backend: `BREVO_API_KEY` or `RESEND_API_KEY` (SMTP is blocked on Render's free tier), plus `DEFAULT_FROM_EMAIL`. `EMAIL_BACKEND_PRIORITY` sets the order.

Templates: `backend/apps/accounts/templates/accounts/emails/password_reset.{txt,html}`.
