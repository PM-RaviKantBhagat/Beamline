"""Optional server-side speech-to-text integration for recorded voice complaints."""
import os

import httpx


class SpeechToTextUnavailable(RuntimeError):
    """Raised when speech-to-text is configured but cannot produce a transcript."""


def speech_to_text_configured() -> bool:
    return bool(os.getenv("OPENAI_API_KEY", "").strip())


async def transcribe_audio(data: bytes, filename: str, content_type: str) -> str | None:
    """Transcribe a completed recording, or return None when no provider key is configured."""
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        return None

    model = os.getenv("BEAMLINE_ASR_MODEL", "gpt-transcribe").strip() or "gpt-transcribe"
    base_url = os.getenv("OPENAI_API_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    try:
        timeout = float(os.getenv("BEAMLINE_ASR_TIMEOUT_SECONDS", "75"))
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(
                f"{base_url}/audio/transcriptions",
                headers={"Authorization": f"Bearer {api_key}"},
                data={"model": model, "response_format": "json"},
                files={"file": (filename, data, content_type)},
            )
            response.raise_for_status()
            body = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise SpeechToTextUnavailable("The speech-to-text provider could not process this recording") from exc

    transcript = body.get("text") if isinstance(body, dict) else None
    if not isinstance(transcript, str) or len(transcript.strip()) < 2:
        raise SpeechToTextUnavailable("The speech-to-text provider returned an empty transcript")
    return transcript.strip()
