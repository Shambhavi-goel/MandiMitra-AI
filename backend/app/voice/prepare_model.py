"""Download the configured multilingual speech model once, not during inference."""
from app.config import settings

def main():
    from faster_whisper.utils import download_model
    from app.voice.offline_stt import MODEL_MARKER, model_files_present, model_ready

    path = settings.speech_model_dir
    size = settings.offline_model_size
    if model_ready():
        print(f"Offline Whisper {size} model is already present: {path}")
        return
    path.mkdir(parents=True, exist_ok=True)
    marker = path / MODEL_MARKER
    if marker.exists() and marker.read_text(encoding="utf-8").strip() != size:
        raise RuntimeError("This directory contains a different Whisper model. Select a separate OFFLINE_MODEL_PATH.")
    # Public model files, no account or API key needed. No microphone input.
    download_model(size, output_dir=str(path))
    if not model_files_present(path):
        raise RuntimeError("Model preparation is incomplete; retry when internet is available.")
    marker.write_text(size + "\n", encoding="utf-8")
    print(f"Offline multilingual Whisper {size} prepared: {path}")

if __name__ == "__main__":
    main()
