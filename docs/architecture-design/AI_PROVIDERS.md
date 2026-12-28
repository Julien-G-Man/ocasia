# AI Provider System

The Django AI engine uses a multi-provider AI orchestrator (`apps/core/ai_engine/client.py`) that tries
providers in priority order and falls back automatically when one fails.

## How It Works

`AIClient.generate_content()` iterates through the configured provider list. The first
provider that returns a non-empty response wins. If every provider fails, an
`APIIntegrationError` is raised (or an empty string is returned when
`raise_on_error=False`).

```
Request → openai → claude → gemini → deepseek → huggingface
             ↓ fail   ↓ fail   ↓ success → response
```

The order is fixed in `apps/core/config.py`; the environment cannot change it.

Only API keys and model names need to be in the environment. URLs and default models live in
`apps/core/config.py`. A provider uses its default model when none is set, and retries with the
default once when the configured model fails.

## Supported Providers

| Provider key      | Env var(s)                                                              | Notes                              |
|-------------------|-------------------------------------------------------------------------|------------------------------------|
| `openai`          | `OPENAI_API_KEY`, `OPENAI_MODEL`                                        | Tried first                        |
| `claude`          | `CLAUDE_API_KEY`, `CLAUDE_MODEL`                                        | Anthropic SDK; see section below   |
| `nvidia_deepseek` | `NVIDIA_DEEPSEEK_API_KEY`, `NVIDIA_DEEPSEEK_MODEL`, `NVIDIA_DEEPSEEK_THINKING` | Not in the order                   |
| `nvidia_openai`   | `NVIDIA_OPENAI_API_KEY`, `NVIDIA_OPENAI_MODEL`                          | Not in the order                   |
| `deepseek`        | `DEEPSEEK_API_KEY`, `DEEPSEEK_MODEL`                                    | OpenAI-compatible endpoint         |
| `gemini`          | `GEMINI_API_KEY`, `GEMINI_MODEL`                                        | Interactions API                   |
| `huggingface`     | `HUGGING_FACE_API_TOKEN`, `HUGGING_FACE_MODEL`                          |                                    |

A provider is silently skipped when its API key is missing — no error is raised, the
orchestrator just moves to the next one.

## OpenAI Integration

The default model is `gpt-5.6-luna`, for both `OPENAI_MODEL` and the tutor's `TUTOR_MODEL`. The tutor
is OpenAI-only, so it has no fallback provider.

Calls go to Chat Completions with `reasoning_effort` set to `none` (`OPENAI_REASONING_EFFORT` in
`apps/core/config.py`). At any other effort this model rejects function tools and a custom
`temperature` there; moving off `none` means moving the tutor to the Responses API.

Keep two things in mind when changing the model:

- GPT-5 models take `max_completion_tokens`, not `max_tokens`.
- `gpt-4o` models reject `reasoning_effort`, so an old `TUTOR_MODEL` override breaks the tutor.

## Claude Integration

Claude uses the official **`anthropic` Python SDK** (`anthropic.AsyncAnthropic`), not raw
HTTP. The SDK client is created once per `AIClient` instance (in `_refresh_keys`) and
reused across requests so the underlying HTTP connection pool stays warm.

### Environment variables

| Variable       | Required | Default             | Description                        |
|----------------|----------|---------------------|------------------------------------|
| `CLAUDE_API_KEY` | Yes    | —                   | Anthropic API key                  |
| `CLAUDE_MODEL`   | No     | `claude-sonnet-5-6` | Model ID — see valid IDs below     |

### Valid model IDs

| Model              | ID                    |
|--------------------|-----------------------|
| Claude Opus 5.6    | `claude-opus-5-6`     |
| Claude Sonnet 5.6  | `claude-sonnet-5-6`   |
| Claude Haiku 5.5   | `claude-haiku-5-5`    |

Use the IDs exactly as written.

### Minimal local setup

Add to `backend/.env`:

```bash
CLAUDE_API_KEY=sk-ant-...
# Optional — override the model
# CLAUDE_MODEL=claude-sonnet-5-6
```

### Error mapping

The SDK raises typed exceptions which `_call_claude` maps to `APIIntegrationError` so
the orchestrator's fallback logic works uniformly:

| SDK exception                | Mapped to                                   |
|------------------------------|---------------------------------------------|
| `anthropic.AuthenticationError` | `APIIntegrationError` (bad key)          |
| `anthropic.RateLimitError`      | `APIIntegrationError` (rate limit)       |
| `anthropic.APIStatusError`      | `APIIntegrationError` (other HTTP error) |

## Adding a New Provider

1. Add key attributes in `_refresh_keys()`.
2. Add a branch in `generate_content()` matching on the provider name string.
3. Implement `_call_<name>(self, client, prompt, max_tokens, timeout)` returning `str`.
4. Document the new env vars in this file and in `QUICK_REFERENCE.md`.
