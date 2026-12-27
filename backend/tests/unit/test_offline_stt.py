from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.config import Settings, settings
from app.voice import offline_stt, prepare_model


def fake_weights(path: Path, size: str | None = None):
    path.mkdir(parents=True, exist_ok=True)
    for name in ("model.bin", "config.json", "tokenizer.json", "vocabulary.txt"):
        (path / name).write_bytes(b"test placeholder")
    if size:
        (path / offline_stt.MODEL_MARKER).write_text(size + "\n")


def test_default_and_legacy_model_location():
    config = Settings(_env_file=None, offline_model_size="small", offline_model_path="")
    assert config.speech_model_dir == Path("local_models/whisper-small")
    config.offline_model_path = "local_models/whisper-tiny"
    assert config.speech_model_dir == Path("local_models/whisper-small")
    config.offline_model_size = "tiny"
    assert config.speech_model_dir == Path("local_models/whisper-tiny")
    config.offline_model_path = "custom_model"
    assert config.speech_model_dir == Path("custom_model")


def test_prepare_small_never_overwrites_old_tiny(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(settings, "offline_model_size", "small")
    monkeypatch.setattr(settings, "offline_model_path", "local_models/whisper-tiny")
    old = Path("local_models/whisper-tiny")
    fake_weights(old)
    original = (old / "model.bin").read_bytes()
    assert not offline_stt.model_ready()
    calls = []

    def fake_download(size, output_dir):
        calls.append((size, Path(output_dir)))
        fake_weights(Path(output_dir))

    monkeypatch.setattr("faster_whisper.utils.download_model", fake_download)
    prepare_model.main()
    assert calls == [("small", Path("local_models/whisper-small"))]
    assert offline_stt.model_ready()
    assert (old / "model.bin").read_bytes() == original
    prepare_model.main()
    assert len(calls) == 1


def test_wrong_or_incomplete_model_is_not_ready(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "offline_model_size", "small")
    monkeypatch.setattr(settings, "offline_model_path", str(tmp_path))
    fake_weights(tmp_path, "tiny")
    assert not offline_stt.model_ready()
    with pytest.raises(RuntimeError, match="different Whisper model"):
        prepare_model.main()
    (tmp_path / offline_stt.MODEL_MARKER).write_text("small\n")
    (tmp_path / "model.bin").write_bytes(b"")
    assert not offline_stt.model_ready()


@pytest.mark.parametrize("language", [None, "hi", "en"])
def test_transcription_is_local_and_uses_beam_and_hints(tmp_path, monkeypatch, language):
    monkeypatch.setattr(settings, "offline_model_size", "small")
    monkeypatch.setattr(settings, "offline_model_path", str(tmp_path))
    monkeypatch.setattr(settings, "offline_beam_size", 5)
    monkeypatch.setattr(settings, "offline_retail_hints", True)
    monkeypatch.setattr(offline_stt, "_model", None)
    monkeypatch.setattr(offline_stt, "_model_key", None)
    fake_weights(tmp_path, "small")
    mock_model = Mock()
    mock_model.transcribe.return_value = (
        [SimpleNamespace(text="Stock of rice", no_speech_prob=.1),
         SimpleNamespace(text="ignored noise", no_speech_prob=.95)],
        SimpleNamespace(language=language or "hi"),
    )
    constructor = Mock(return_value=mock_model)
    monkeypatch.setattr("faster_whisper.WhisperModel", constructor)
    monkeypatch.setattr("faster_whisper.audio.decode_audio", lambda *args, **kwargs: [0] * 16000)
    assert offline_stt.transcribe(b"audio", language) == ("Stock of rice", language or "hi")
    constructor.assert_called_once_with(
        str(tmp_path.resolve()), device="cpu", compute_type="int8",
        cpu_threads=settings.offline_cpu_threads, local_files_only=True,
    )
    kwargs = mock_model.transcribe.call_args.kwargs
    assert kwargs["beam_size"] == 5
    assert kwargs["task"] == "transcribe"
    assert kwargs["language"] is language
    assert "stock" in kwargs["hotwords"]
    assert kwargs["vad_filter"] is True
    assert kwargs["condition_on_previous_text"] is False
    offline_stt.transcribe(b"audio", language)
    assert constructor.call_count == 1


def test_hints_can_be_disabled(monkeypatch):
    monkeypatch.setattr(settings, "offline_retail_hints", False)
    assert offline_stt.retail_hotwords("hi") is None
