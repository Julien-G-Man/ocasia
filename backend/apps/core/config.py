"""Compatibility settings adapter for Django's in-process AI engine."""

from __future__ import annotations

import os

from django.conf import settings as django_settings


_DEFAULTS = {
    "OPENAI_API_KEY": "",
    "OPENAI_MODEL": "gpt-4o-mini",
    "CLAUDE_API_KEY": "",
    "CLAUDE_MODEL": "claude-sonnet-5-6",
    "CLAUDE_API_URL": "https://api.anthropic.com",
    "CLAUDE_THINKING_ROOM": 2048,  # thinking tokens count against max_tokens
    "NVIDIA_OPENAI_API_KEY": "",
    "NVIDIA_OPENAI_API_URL": "https://integrate.api.nvidia.com/v1/chat/completions",
    "NVIDIA_OPENAI_MODEL": "openai/gpt-oss-20b",
    "NVIDIA_DEEPSEEK_API_KEY": "",
    "NVIDIA_DEEPSEEK_API_URL": "https://integrate.api.nvidia.com/v1/chat/completions",
    "NVIDIA_DEEPSEEK_MODEL": "deepseek-ai/deepseek-v3.2",
    "NVIDIA_DEEPSEEK_THINKING": True,
    "DEEPSEEK_API_KEY": "",
    "DEEPSEEK_MODEL": "deepseek-chat",
    "DEEPSEEK_API_URL": "https://api.deepseek.com/v1/chat/completions",
    "GEMINI_API_KEY": "",
    "GEMINI_MODEL": "gemini-4-hydrogen",
    "GEMINI_URL": "https://generativelanguage.googleapis.com/v1beta/interactions",
    "GEMINI_THINKING_ROOM": 2048,  # thinking tokens count against max_output_tokens
    "HUGGING_FACE_API_URL_TEMPLATE": "https://api-inference.huggingface.co/models/{model}",
    "HUGGING_FACE_MODEL": "mistralai/Mixtral-8x7B-Instruct-v0.1",
}


class AISettings:
    """AI provider settings, read from Django settings or the environment."""

    def default(self, name: str):
        """The built-in value, used when the configured one is missing or fails."""
        return _DEFAULTS[name]

    def __getattr__(self, name: str):
        if name == "OPENAI_MODEL":
            return (
                getattr(django_settings, name, None)
                or getattr(django_settings, "TUTOR_MODEL", None)
                or os.getenv(name)
                or os.getenv("TUTOR_MODEL")
                or _DEFAULTS[name]
            )
        if name == "NVIDIA_DEEPSEEK_THINKING":
            configured = getattr(django_settings, name, None)
            if configured is None:
                configured = os.getenv(name)
            if configured is None:
                return _DEFAULTS[name]
            if isinstance(configured, str):
                return configured.strip().lower() in {"1", "true", "yes", "on"}
            return bool(configured)
        if name == "HUGGING_FACE_API_TOKEN":
            return (
                getattr(django_settings, name, None)
                or os.getenv(name)
                or os.getenv("HUGGING_FACE_API_KEY", "")
            )
        if name == "provider_list":
            value = (
                getattr(django_settings, "AI_PROVIDER_ORDER", None)
                or os.getenv("AI_PROVIDER_ORDER")
                or os.getenv("AI_PROVIDER_PRIORITY")
                or "openai,claude,gemini,nvidia_deepseek,nvidia_openai"
            )
            return [item.strip() for item in value.split(",") if item.strip()]

        default = _DEFAULTS.get(name)
        if default is None:
            raise AttributeError(name)
        configured = getattr(django_settings, name, None)
        if configured is None:
            configured = os.getenv(name)
        return default if configured in (None, "") else configured


settings = AISettings()
