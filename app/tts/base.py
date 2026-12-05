"""Text-to-speech provider interface, so the voice engine can be swapped later."""
from typing import Protocol


class TTSProvider(Protocol):
    name: str

    def ready(self) -> bool:
        """True once voices are loaded and speech can be made."""

    def synthesize(self, text: str, role: str, rate: float = 1.0) -> bytes | None:
        """Return WAV bytes for `text` in the voice for `role` ('ground', 'tower', 'atis')."""
