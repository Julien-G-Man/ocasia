"""Read REDIS_URL defensively: a bad value must not take the whole API down."""

import logging

SCHEMES = ("redis://", "rediss://", "unix://")


def usable_redis_url(raw: str) -> str:
    """The URL without stray quotes or spaces, or "" if Redis cannot parse it."""
    url = raw.strip().strip("\"'").strip()
    if url and not url.startswith(SCHEMES):
        # The value holds a password, so it is deliberately not logged.
        logging.getLogger(__name__).error(
            "REDIS_URL is ignored: it does not start with redis://, rediss:// or unix://. "
            "Using the in-memory cache and channel layer instead."
        )
        return ""
    return url
