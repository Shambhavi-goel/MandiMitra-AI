"""Download the small multilingual speech model once, not during inference."""
from pathlib import Path
from app.config import settings

def main():
    from faster_whisper.utils import download_model
    from app.voice.offline_stt import model_ready

    path = Path(settings.offline_model_path)
    if model_ready():
        print(f"Offline speech model is already present: {path}")
        return
    path.mkdir(parents=True, exist_ok=True)
    # Public model files, no account or API key needed. No microphone input.
    download_model("tiny", output_dir=str(path))
    if not model_ready():
        raise RuntimeError("Model preparation is incomplete; retry when internet is available.")
    print(f"Offline multilingual model prepared: {path}")

if __name__ == "__main__":
    main()
