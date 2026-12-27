"""Clean up environment values before anything reads them."""


def strip_env_values(environ) -> None:
    """Trim whitespace pasted around values; a newline in an API key breaks requests."""
    for name, value in list(environ.items()):
        if value != value.strip():
            environ[name] = value.strip()
