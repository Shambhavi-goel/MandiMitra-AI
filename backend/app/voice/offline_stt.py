"""Local CPU speech-to-text. Audio never leaves this process.

A model must be prepared explicitly. Request handling never downloads weights
or sends audio to any external service.
"""
from __future__ import annotations

from io import BytesIO
from pathlib import Path
import threading

from app.config import settings

MAX_AUDIO_BYTES = 2 * 1024 * 1024
MAX_SECONDS = 20
_REQUIRED = ("model.bin", "config.json", "tokenizer.json")
_lock = threading.Lock()
_model = None


def model_ready() -> bool:
    path = Path(settings.offline_model_path)
    return all((path / name).is_file() for name in _REQUIRED)


class SpeechUnavailable(Exception):
    pass


def transcribe(data: bytes, language: str | None = None) -> tuple[str, str]:
    global _model
    if not model_ready():
        raise SpeechUnavailable("Offline speech model is not installed. You can still type commands.")
    if not data or len(data) > MAX_AUDIO_BYTES:
        raise ValueError("Record a short command of up to 20 seconds.")
    try:
        from faster_whisper import WhisperModel
        from faster_whisper.audio import decode_audio
    except ImportError as exc:
        raise SpeechUnavailable("Offline speech engine is not installed.") from exc

    # Audio is decoded and evaluated locally. The browser enforces a recording
    # limit too; backend duration and size checks still protect the endpoint.
    try:
        waveform = decode_audio(BytesIO(data), sampling_rate=16000)
    except Exception as exc:
        raise ValueError("Couldn't read the audio recording. Try again or type your command.") from exc
    if not 4000 <= len(waveform) <= 16000 * MAX_SECONDS:
        raise ValueError("Record between a quarter of a second and 20 seconds of speech.")

    with _lock:
        if _model is None:
            _model = WhisperModel(str(Path(settings.offline_model_path).resolve()), device="cpu",
                                  compute_type="int8", cpu_threads=max(1, min(8, settings.offline_cpu_threads)),
                                  local_files_only=True)
        segments, info = _model.transcribe(
            waveform, language=language, task="transcribe", beam_size=1,
            vad_filter=True, condition_on_previous_text=False, temperature=0.0,
        )
        transcript = " ".join(segment.text.strip() for segment in segments
                              if segment.no_speech_prob < 0.6).strip()
    return transcript, info.language
