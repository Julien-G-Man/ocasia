# Render Deployment Guide

One Django service runs the API, the AI features and the WebSocket server. The
frontend is deployed separately (Vercel).

## Django Service

`render.yaml` defines the service, which is built from `backend/Dockerfile`.
Dependencies are locked in `backend/uv.lock`.

### Service settings

| Setting | Value |
|---|---|
| Runtime | Docker |
| Root Directory | `backend` |
| Dockerfile Path | `./Dockerfile` |
| Docker Build Context Directory | `.` |
| Docker Command | empty (the Dockerfile migrates, then starts `uvicorn`) |

There is no build command: the image installs dependencies and collects static files.
Migrations run when the container starts; if one fails, the deploy fails.

### Required environment

- `SECRET_KEY`
- `DEBUG=False`
- `DATABASE_URL`
- `ALLOWED_HOSTS=<backend-hostnames>`
- `CORS_ALLOWED_ORIGINS=<frontend-origins>`
- `CSRF_TRUSTED_ORIGINS=<frontend-origins>`
- `OPENAI_API_KEY` (AI tutor and document search)
- keys for the other AI providers you use (see `docs/architecture-design/AI_PROVIDERS.md`)

## Retired FastAPI Service

The former `lamla-fastapi` service is no longer part of `render.yaml`. Removing it
from the file does not stop it: suspend it in the Render dashboard, and remove the
`FASTAPI_BASE_URL` and `FASTAPI_SECRET` variables from the Django service.

## Verify After Deploy

- Django `GET /health/` returns 200
- Frontend login, quiz, flashcards, Clash and AI Tutor work end-to-end
