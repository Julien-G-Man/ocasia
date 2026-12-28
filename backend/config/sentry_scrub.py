"""Remove secrets from Sentry events before they leave the server."""

import os
import re

# API keys by shape, and anything sent as a bearer token.
_KEY_SHAPES = re.compile(r"(?:sk-|nvapi-|hf_|AIza)[A-Za-z0-9_\-]{8,}|(?<=Bearer )[^\s'\"]+")
_SECRET_NAMES = ("KEY", "SECRET", "TOKEN", "PASSWORD", "DATABASE_URL")


def redact_secrets(event, hint=None):
    """Sentry ``before_send`` hook: scrub every string in the event."""
    secrets = [
        value for name, value in os.environ.items()
        if len(value) >= 8 and any(word in name for word in _SECRET_NAMES)
    ]

    def clean(node):
        if isinstance(node, dict):
            return {key: clean(value) for key, value in node.items()}
        if isinstance(node, (list, tuple)):
            return [clean(value) for value in node]
        if isinstance(node, str):
            for secret in secrets:
                node = node.replace(secret, "[redacted]")
            return _KEY_SHAPES.sub("[redacted]", node)
        return node

    return clean(event)
