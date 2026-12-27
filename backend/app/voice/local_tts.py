"""Offline Hindi WAV synthesis via eSpeak NG, without cloud calls or audio files."""
from io import BytesIO
import shutil
import subprocess
import wave

MAX_TTS_CHARS = 1600
MAX_WAV_BYTES = 15 * 1024 * 1024


class VoiceUnavailable(Exception):
    pass


def hindi_voice_ready() -> bool:
    return shutil.which("espeak-ng") is not None


def synthesize_hindi(text: str) -> bytes:
    text = text.strip()
    if not text or len(text) > MAX_TTS_CHARS:
        raise ValueError("Speak a nonempty reply of at most 1600 characters.")
    executable = shutil.which("espeak-ng")
    if not executable:
        raise VoiceUnavailable("Local Hindi voice is unavailable. Rebuild the API image.")
    try:
        # The input is data, never a shell command or an argument containing flags.
        result = subprocess.run(
            [executable, "-v", "hi", "-s", "145", "--stdout", "--stdin"],
            input=text.encode("utf-8"), capture_output=True, check=True, timeout=20,
        )
        if not result.stdout or len(result.stdout) > MAX_WAV_BYTES:
            raise ValueError("Invalid audio size")
        # stdout WAV streams may use an indefinite size header. Rewrite a proper
        # RIFF header for reliable playback in browsers.
        with wave.open(BytesIO(result.stdout), "rb") as source:
            samples = source.readframes(source.getnframes())
            params = source.getparams()
        if not samples:
            raise ValueError("No audio generated")
        output = BytesIO()
        with wave.open(output, "wb") as target:
            target.setparams(params)
            target.writeframes(samples)
        return output.getvalue()
    except (OSError, subprocess.SubprocessError, wave.Error, EOFError, ValueError) as exc:
        raise VoiceUnavailable("Hindi speech generation failed. The reply is still available as text.") from exc
