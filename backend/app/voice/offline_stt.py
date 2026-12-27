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
MODEL_MARKER = ".mandimitra-model"
_lock = threading.Lock()
_model = None
_model_key = None

# Short noun lists, not complete command examples or suggested quantities.
# Hints bias recognition; they never supply missing transactional information.
RETAIL_TERMS_EN = "kirana, atta, chawal, cheeni, udhaar, dal, ghee, namak, mustard oil, stock, ledger, repayment, reorder, rupees, Aashirvaad, Shakti, Saffola, refined oil, Dhara, Fortune, Amul"
RETAIL_TERMS_HI = "किराना, आटा, चावल, चीनी, उधार, दाल, घी, नमक, सरसों का तेल, स्टॉक, बकाया, रुपये, आशीर्वाद, शक्ति, सफोला, रिफाइंड ऑयल, धारा, फॉर्च्यून, अमूल"


def model_files_present(path: Path) -> bool:
    try:
        return (all((path / name).is_file() and (path / name).stat().st_size > 0
                    for name in _REQUIRED)
                and any(f.is_file() and f.stat().st_size > 0 for f in path.glob("vocabulary.*")))
    except OSError:
        return False


def model_ready() -> bool:
    path = settings.speech_model_dir
    if not model_files_present(path):
        return False
    try:
        marker = path / MODEL_MARKER
        if marker.is_file():
            return marker.read_text(encoding="utf-8").strip() == settings.offline_model_size
        # The previous release downloaded Tiny without a marker. Keep that
        # cached model usable when the operator intentionally selects Tiny.
        return settings.offline_model_size == "tiny" and path == Path("local_models/whisper-tiny")
    except OSError:
        return False


def retail_hotwords(language: str | None) -> str | None:
    if not settings.offline_retail_hints:
        return None
    if language == "en":
        return RETAIL_TERMS_EN
    if language == "hi":
        return RETAIL_TERMS_HI + ", atta, chawal, udhaar, stock, sale"
    return RETAIL_TERMS_HI + ", " + RETAIL_TERMS_EN


class SpeechUnavailable(Exception):
    pass


def transcribe(data: bytes, language: str | None = None) -> tuple[str, str]:
    global _model, _model_key
    if not model_ready():
        raise SpeechUnavailable(f"Whisper {settings.offline_model_size.title()} is not prepared. You can still type commands.")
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
        path = str(settings.speech_model_dir.resolve())
        key = (path, settings.offline_model_size, settings.offline_cpu_threads)
        if _model is None or _model_key != key:
            _model = WhisperModel(path, device="cpu",
                                  compute_type="int8", cpu_threads=settings.offline_cpu_threads,
                                  local_files_only=True)
            _model_key = key
        segments, info = _model.transcribe(
            waveform, language=language, task="transcribe", beam_size=settings.offline_beam_size,
            hotwords=retail_hotwords(language),
            vad_filter=True,
            vad_parameters={"min_speech_duration_ms": 120, "min_silence_duration_ms": 500, "speech_pad_ms": 450},
            condition_on_previous_text=False, temperature=0.0,
        )
        transcript = " ".join(segment.text.strip() for segment in segments
                              if segment.no_speech_prob < 0.6).strip()
    return transcript, info.language
