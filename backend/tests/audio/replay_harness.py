"""
WAV audio replay harness for end-to-end acoustic testing.

Usage:
    python tests/audio/replay_harness.py --wav path/to/clip.wav --session-id test-01

This streams the WAV file into the voice WebSocket as PCM16 chunks
and records the transcripts, tool calls, and DB state.

Requires:
    - Running backend with Gemini API key set
    - websockets package: pip install websockets
"""
import argparse
import asyncio
import json
import os
import httpx
import struct
import sys
import wave
from datetime import datetime

try:
    import websockets
except ImportError:
    print("Install websockets: pip install websockets")
    sys.exit(1)


CHUNK_BYTES = 640  # 20 ms at 16 kHz PCM16


def read_wav_as_pcm16(wav_path: str, target_rate: int = 16000) -> bytes:
    """Read a WAV file and return raw PCM16 mono bytes at target_rate."""
    with wave.open(wav_path, "rb") as wf:
        channels = wf.getnchannels()
        width = wf.getsampwidth()
        rate = wf.getframerate()
        frames = wf.readframes(wf.getnframes())

    if width != 2:
        raise ValueError(f"Expected 16-bit WAV, got {width*8}-bit")

    # Convert stereo to mono if needed
    if channels == 2:
        samples = struct.unpack(f"<{len(frames)//2}h", frames)
        mono = [samples[i] for i in range(0, len(samples), 2)]
        frames = struct.pack(f"<{len(mono)}h", *mono)

    # Simple downsampling if rate != target_rate
    if rate != target_rate:
        ratio = rate / target_rate
        samples = struct.unpack(f"<{len(frames)//2}h", frames)
        resampled = [samples[int(i * ratio)] for i in range(int(len(samples) / ratio))]
        frames = struct.pack(f"<{len(resampled)}h", *resampled)

    return frames


async def replay(wav_path: str, session_id: str, ws_url: str, follow_up_text: str | None = None):
    """Stream WAV audio into the voice WebSocket and collect results."""
    print(f"[{datetime.now().isoformat()}] Connecting to {ws_url}")
    results = {
        "session_id": session_id,
        "transcripts": [],
        "tool_calls": [],
        "errors": [],
    }

    pcm_data = read_wav_as_pcm16(wav_path)
    print(f"Loaded {len(pcm_data)} bytes ({len(pcm_data) / 32000:.1f}s of audio)")

    base_url = ws_url.replace("wss://", "https://").replace("ws://", "http://").split("/ws/voice")[0]
    async with httpx.AsyncClient() as client:
        response = await client.post(base_url + "/api/session/login", json={"pin": os.environ.get("DEMO_PIN", "1234")})
        response.raise_for_status()
        token = client.cookies["mandimitra_session"]
    async with websockets.connect(ws_url, additional_headers={"Cookie": f"mandimitra_session={token}"}) as ws:
        # Send audio in chunks
        async def send_audio():
            for i in range(0, len(pcm_data), CHUNK_BYTES):
                chunk = pcm_data[i : i + CHUNK_BYTES]
                await ws.send(chunk)
                await asyncio.sleep(0.02)  # 20 ms pacing
            print("Audio stream complete")
            await asyncio.sleep(5)  # Wait for final response

        async def receive_messages():
            try:
                async for msg in ws:
                    if isinstance(msg, bytes):
                        continue  # audio playback
                    try:
                        data = json.loads(msg)
                        msg_type = data.get("type")

                        if msg_type == "transcript":
                            entry = {"role": data["role"], "text": data["text"]}
                            results["transcripts"].append(entry)
                            print(f"  [{data['role']}] {data['text']}")

                            # Send follow-up after agent finishes speaking
                            if data["role"] == "assistant" and follow_up_text:
                                # Inject affirmative as text control (demo mode)
                                await ws.send(json.dumps({
                                    "type": "text_inject",
                                    "text": follow_up_text,
                                }))

                        elif msg_type == "tool_result":
                            results["tool_calls"].append({
                                "tool": data["tool"],
                                "result": data["result"],
                            })
                            print(f"  [tool] {data['tool']} → {data['result'].get('status')}")

                        elif msg_type == "error":
                            results["errors"].append(data["message"])
                            print(f"  [error] {data['message']}")

                    except json.JSONDecodeError:
                        pass
            except websockets.ConnectionClosed:
                pass

        await asyncio.gather(send_audio(), receive_messages())

    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="WAV replay harness for MandiMitra")
    parser.add_argument("--wav", required=True, help="Path to WAV file")
    parser.add_argument("--session-id", default="replay-01", help="Session ID")
    parser.add_argument("--ws-url", default="ws://localhost:8000/ws/voice")
    parser.add_argument("--follow-up", default="haan kar do", help="Affirmative to send after read-back")
    args = parser.parse_args()

    results = asyncio.run(replay(args.wav, args.session_id, args.ws_url, args.follow_up))
    print("\n=== Replay Summary ===")
    print(f"Transcripts: {len(results['transcripts'])}")
    print(f"Tool calls:  {len(results['tool_calls'])}")
    print(f"Errors:      {len(results['errors'])}")
    if results["tool_calls"]:
        print("Tool sequence:", [t["tool"] for t in results["tool_calls"]])
