"""Score a local audio file's transcript without creating any transaction.

Usage (backend directory): python tests/audio/replay_harness.py sample.wav --language hi
Prepare the on-device speech model first; no network API is involved.
"""
import argparse
from pathlib import Path
from app.voice.offline_stt import transcribe, MAX_AUDIO_BYTES


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("audio", type=Path)
    parser.add_argument("--language", choices=["hi", "en", "auto"], default="auto")
    args = parser.parse_args()
    if args.audio.stat().st_size > MAX_AUDIO_BYTES:
        parser.error("Audio exceeds the size limit")
    text, detected = transcribe(args.audio.read_bytes(), None if args.language == "auto" else args.language)
    print(f"Detected language: {detected}\nTranscript: {text}")


if __name__ == "__main__":
    main()
