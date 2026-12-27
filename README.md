# Ocasia

An AI-powered academic learning platform — quiz generation, spaced-repetition flashcards,
a tool-calling AI tutor with document RAG, live multiplayer quiz battles (Clash), and
performance tracking. Built by students at KNUST, Ghana.

![Ocasia system overview: a React app on Vercel calls one Django service on Render, which runs the tutor agent, the REST API and live Clash games, and talks to LLM providers, PostgreSQL with pgvector, Redis, Cloudinary and Paystack.](docs/images/architecture.png)

## Tech Stack

| Layer | Technology | Role |
|---|---|---|
| Frontend | React + Vite | Web app — hosted on Vercel |
| API + AI runtime | Django + Django REST Framework | Auth, persistence, sessions, and the in-process LangChain tutor agent |
| Tutor agent | Django + LangChain (`langchain-core`, `langchain-openai`) | Tool-calling loop, SSE streaming, RAG tools |
| Vector database | PostgreSQL + pgvector | Tutor document embeddings (HNSW cosine index) |
| Database | PostgreSQL (Neon) | All relational data, including tutor sessions and messages |
| Cache / channel layer | Redis (Upstash Redis) | Django Channels WebSocket pub/sub (Clash) + view-level response caching (dashboard, quiz, flashcards, admin stats) |
| Realtime | Django Channels + ASGI | WebSocket connections for live Clash game |
| Embeddings | OpenAI `text-embedding-3-small` | Document chunking → pgvector search |
| Primary AI | OpenAI | Tool use, agent loop, content generation |
| AI fallbacks | Claude, NVIDIA NIM, Azure OpenAI, DeepSeek, Gemini, HuggingFace | Provider cascade on failure |
| Payments | Paystack | Donation payment processing — initiate, verify, webhook |
| File storage | Cloudinary | Material images and uploaded files — served via Cloudinary CDN |
| Hosting | Render (Django), Vercel (React) | Production deployment |

## Start Here

- Setup guide: `docs/setup-configuration/GETTING_STARTED.md`
- Quick reference: `docs/setup-configuration/QUICK_REFERENCE.md`
- Architecture: `docs/architecture-design/ARCHITECTURE.md`
- Agent + RAG: `docs/architecture-design/AGENT_IMPLEMENTATION.md`
- Tutor RAG (pgvector): `docs/architecture-design/TUTOR_RAG_PGVECTOR.md`
- Tutor feature: `docs/features/TUTOR.md`
- Frontend routes: `docs/frontend/ROUTES_AND_PAGES.md`
- Security: `docs/security-reference/SECURITY.md`

## Service Map

```
Browser
  │
  ├─── HTTPS ──► Vercel (React SPA)
  │                └── /clash/share/:code/ ──► Render (Django) [OG preview + redirect]
  │
  └─── HTTPS ──► Render (Django :8000)
                  ├── auth, tutor, quiz, flashcards, dashboard, materials, clash
                  ├── tutor agent (LangChain) ──► OpenAI / Claude / NVIDIA / Azure / ...
                  ├── tutor RAG ──► PostgreSQL + pgvector
                  ├── material uploads ──► Cloudinary (file storage + CDN)
                  └── ws://.../ws/clash/:code/ ──► Django Channels
                                                  └── Upstash Redis (channel layer)
```

All AI work runs in-process inside Django.

## Local Development

**1. Django (API + tutor, port 8000)**, with [uv](https://docs.astral.sh/uv/) installed:
```bash
cd backend
uv run run.py
```
This installs the locked dependencies on first use. Run `uv run manage.py migrate` once
before that, and again when migrations change.

**2. React (frontend, port 5173)**
```bash
cd frontend
npm install
npm run dev
```

## Testing

Tests live next to each app in `backend/apps/<app>/tests/` and use Django's test runner
(no pytest). The shared runner is `backend/tests/run.py`.

```bash
cd backend
uv run tests/run.py --list          # discover app suites
uv run tests/run.py quiz            # run one app
uv run tests/run.py tutor quiz      # run several
uv run tests/run.py quiz --keepdb   # reuse the test database between runs
```

### Patterns

- **Pure logic** → `SimpleTestCase` (no DB). Async functions get `async def test_*` methods.
- **Database-backed logic** → `TestCase` (each test runs in a transaction that is rolled back).
- **Views** → build a request with DRF `APIRequestFactory`, call `MyView.as_view()(request)`,
  and use `force_authenticate(request, user=user)` for auth cases. No live server or URL
  resolution required.
- **Mock at the import site.** Views import service functions directly, so patch
  `apps.<app>.views.<function>`, e.g. `@patch("apps.quiz.views.generate_quiz", new_callable=AsyncMock)`.
- **Never call real AI providers.** Patch `apps.<app>.services.ai_client.generate_text`
  with `AsyncMock`; return JSON strings (or dicts) that the service parses.
- **Async services from sync tests** → wrap calls with `async_to_sync(...)`.
- **File uploads** → `SimpleUploadedFile(name, content, content_type=...)` with
  `format="multipart"` on the request factory.
- **Caches** → `cache.clear()` in `setUp`; `TestCase` does not roll back the cache.
- **Error contracts** → use `assertRaisesMessage` for service errors and assert the DRF
  response `error` payload for view errors.

### CI and deploy gate

`.github/workflows/backend-tests.yml` runs the `tutor`, `quiz`, `flashcards` and `clash` suites on pushes and PRs
that touch `backend/**`, `render.yaml`, or the workflow itself. It uses a
`pgvector/pgvector:pg17` Postgres service, applies migrations, then runs `tests/run.py tutor quiz flashcards clash`. A second job builds the production
Docker image.

The Render service uses `autoDeployTrigger: checksPass` in `render.yaml`, so a commit with
a failing test check does not deploy. Render must be synced from `render.yaml` (or the
setting changed in the dashboard) for this to take effect.

## Health Checks

- Django: `GET /health/`

## One Service

The platform originally ran two services: Django as an API gateway and a separate
FastAPI `ai_service` for AI work. All AI work now runs in-process inside Django.

### Gains

- **One deployable.** One process to build, deploy, monitor, and roll back.
- **No internal network hop.** No `X-Internal-Secret` calls, no second health check,
  and no cross-service failure mode between Django and the AI layer.
- **Shared platform primitives.** Auth, cache, ORM, settings, and logging are reused by
  AI features instead of being duplicated or proxied.
- **Simpler local setup.** One backend process instead of two.

### Trade-offs

- **Shared worker budget.** AI work runs on the Django worker's event loop, so long or
  heavy tool calls need per-tool timeouts and bounded concurrency (already implemented).
- **Fewer scaling axes.** API and AI workloads scale together instead of independently.
- **Larger Django image.** LangChain and provider SDKs ship with the API process.
- **One blast radius.** A deploy or rollback affects API and AI behavior together.

### Status

FastAPI is retired. Nothing in the app calls it and it is no longer deployed. The
`ai_service/` folder is kept in the repository for reference only.

## Key Design Rules

- **Django owns auth, persistence, and the tutor agent loop.**
- **The tutor streams SSE directly from Django** — the browser never calls FastAPI.
- **RAG is pgvector-backed** and scoped by document/session, not an external vector DB.
- **Per-tool timeouts and normalized errors** keep a slow tool from hanging a turn.
- Use `docs/README.md` as the canonical documentation index.