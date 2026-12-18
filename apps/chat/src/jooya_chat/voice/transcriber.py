"""Voice notes to text through Resana Core. Jooya does not store the recording: it goes to Core in one
request and only the text comes back."""

from typing import Optional

from py_common.core_client import CoreClient, get_core_client
from py_common.errors import problem

MAX_AUDIO_BYTES = 10 * 1024 * 1024
MAX_TRANSCRIPT = 20_000  # TurnRequest.message


class VoiceTranscriptionAdapter:
    """Raises ``CoreError`` when Core cannot transcribe; there is no substitute text."""

    def __init__(self, core: Optional[CoreClient] = None):
        self._core = core

    async def transcribe(
        self,
        audio_content: bytes,
        mime_type: str = "audio/ogg",
        language: str = "fa",
    ) -> str:
        if not audio_content:
            raise problem(422, "empty-audio", "Empty Recording", "The voice note has no sound in it.")
        if len(audio_content) > MAX_AUDIO_BYTES:
            raise problem(413, "audio-too-large", "Recording Too Large", "Send a voice note under 10 MB.")
        body = await (self._core or get_core_client()).call(
            "POST",
            "/ai/audio/transcriptions",
            timeout=95,  # Core can spend 90s on the recording. The web proxy allows 110s.
            files={"file": ("voice", audio_content, mime_type)},
            data={"language": language},
        )
        result = body.get("text") if isinstance(body, dict) else None
        text = result.strip() if isinstance(result, str) else ""
        if len(text) > MAX_TRANSCRIPT:
            raise problem(422, "transcript-too-long", "Recording Too Long", "Send a shorter voice note.")
        if not any(char.isalnum() for char in text):
            raise problem(
                422, "no-speech", "Nothing Heard", "No words could be heard in the voice note."
            )
        return text
