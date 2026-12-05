"""Speech-to-text provider interface, so the engine can be swapped later."""
from typing import Protocol


class STTProvider(Protocol):
    name: str

    def transcribe(self, audio: bytes, filename: str, mime: str,
                   prompt: str, keywords: list[str]) -> str:
        """Return the text the pilot said."""
