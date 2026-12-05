"""OpenAI speech-to-text (gpt-transcribe). Audio is never stored: it's sent from memory."""
from functools import lru_cache

from app.config import get_settings


class OpenAISTT:
    name = "openai"

    def __init__(self, api_key: str, model: str):
        import openai
        self.client = openai.OpenAI(api_key=api_key)
        self.model = model

    def transcribe(self, audio: bytes, filename: str, mime: str,
                   prompt: str, keywords: list[str]) -> str:
        result = self.client.audio.transcriptions.create(
            model=self.model,
            file=(filename, audio, mime),
            language="en",
            prompt=prompt,
            keywords=keywords,
        )
        return (result.text or "").strip()


@lru_cache
def get_stt() -> OpenAISTT | None:
    """None when no OpenAI key is set (the browser's own speech recognition is used instead)."""
    s = get_settings()
    if not s.openai_api_key:
        return None
    return OpenAISTT(s.openai_api_key, s.stt_model)
