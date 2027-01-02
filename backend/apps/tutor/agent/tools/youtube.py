"""
Agent tool: extract_youtube_transcript

Fetches the full transcript and title from a YouTube URL.
This is a deterministic tool (no LLM involved). It is safe to
expose to the AI as it cannot modify any state.
"""

from apps.core.shared.youtube import fetch_youtube_content


async def extract_youtube_transcript(url: str) -> dict:
    """
    Agent tool handler. Returns:
        {"text": str, "title": str, "video_id": str}
    Raises ValueError with a user-facing message on any expected failure.
    """
    return await fetch_youtube_content(url, source="tutor")
