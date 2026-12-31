# Email Verification

The backend creates the token **and** emails the link. The API never returns the uid or token.

## Flow

1. `POST /api/auth/signup/` returns `{ token, user }` and emails `FRONTEND_URL/auth/verify-email?uid=..&token=..` to the new address.
2. The link opens the verify page, which calls `POST /api/auth/verify-email/` `{ "uid", "token" }` and receives `{ detail, user }`.
3. `POST /api/auth/resend-verification/` (auth required, 5/hour) emails a fresh link and returns `{ detail }`.

## Rules

- Never return or log the uid/token or the link.
- Changing the account email (`POST /api/profile/update-profile/`) clears the verified status and emails a link to the new address.
- Verification tokens use their own generator (`email_verification_tokens` in `apps/accounts/services.py`). A link is tied to the address it was sent to and expires after `PASSWORD_RESET_TIMEOUT` (Django default: 3 days).
- Delivery failures do not fail signup; the user can resend.
- Google sign-ups are verified by Google. They get a welcome email from EmailJS on the frontend (`VITE_EMAILJS_TEMPLATE_WELCOME`).

## Configuration

Same backend email settings as [PASSWORD_RESET.md](PASSWORD_RESET.md). Templates: `backend/apps/accounts/templates/accounts/emails/verify_email.{txt,html}`.
