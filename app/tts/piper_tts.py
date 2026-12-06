"""Piper text-to-speech: free, runs on the server's CPU, returns WAV audio.

Voices are downloaded once when the server starts (in a background thread), never during a
request. Until they're ready, the browser falls back to its own built-in voice.
"""
import io
import logging
import subprocess
import sys
import threading
import wave
from pathlib import Path

from app.config import get_settings

log = logging.getLogger("atc.tts")
TAIL_SILENCE_S = 0.25


class PiperTTS:
    name = "piper"

    def __init__(self, voices_dir: str, voice_names: dict[str, str]):
        self.dir = Path(voices_dir)
        self.voice_names = voice_names     # role -> voice name
        self.voices: dict[str, object] = {}
        self.lock = threading.Lock()
        self._ready = threading.Event()
        self.error: str | None = None

    def ready(self) -> bool:
        return self._ready.is_set()

    def start(self) -> None:
        threading.Thread(target=self._load, daemon=True, name="piper-load").start()

    def _load(self) -> None:
        try:
            from piper_tts import PiperVoice
            self.dir.mkdir(parents=True, exist_ok=True)
            missing = [v for v in set(self.voice_names.values())
                       if not (self.dir / f"{v}.onnx").exists()]
            if missing:
                log.info("downloading Piper voices: %s", missing)
                subprocess.run([sys.executable, "-m", "piper_tts.download_voices",
                                "--data-dir", str(self.dir), *missing], check=True)
            loaded = {}
            for name in set(self.voice_names.values()):
                loaded[name] = PiperVoice.load(str(self.dir / f"{name}.onnx"))
            self.voices = {role: loaded[name] for role, name in self.voice_names.items()}
            self._ready.set()
            log.info("Piper voices ready: %s", self.voice_names)
        except Exception as e:  # noqa: BLE001 — any failure means "use the browser voice"
            self.error = f"{type(e).__name__}: {e}"
            log.error("Piper failed to load, browser voice will be used: %s", self.error)

    def synthesize(self, text: str, role: str, rate: float = 1.0) -> bytes | None:
        if not self.ready() or not text.strip():
            return None
        from piper_tts import SynthesisConfig
        voice = self.voices.get(role) or self.voices["ground"]
        rate = max(0.8, min(1.4, rate))
        cfg = SynthesisConfig(length_scale=1.0 / rate)
        buf = io.BytesIO()
        with self.lock, wave.open(buf, "wb") as w:   # one synthesis at a time per process
            voice.synthesize_wav(text, w, syn_config=cfg)
            # Piper stops right on the last sound. A little silence after it means the last
            # word is never clipped (audio devices, especially Bluetooth, cut the very end).
            w.writeframes(b"\x00" * (w.getsampwidth() * w.getnchannels()
                                      * int(w.getframerate() * TAIL_SILENCE_S)))
        return buf.getvalue()


_provider: PiperTTS | None = None


def get_tts() -> PiperTTS | None:
    return _provider


def start_tts() -> None:
    """Called once at server start."""
    global _provider
    s = get_settings()
    if s.tts_provider != "piper":
        return
    _provider = PiperTTS(s.voices_dir, {
        "ground": s.tts_voice_ground,
        "tower": s.tts_voice_tower,
        "atis": s.tts_voice_atis,
    })
    _provider.start()
