/**
 * AudioWorkletProcessor: captures microphone audio, downsamples to 16 kHz,
 * converts Float32 to Int16 PCM and posts 20 ms frames.
 */
class CaptureProcessor extends AudioWorkletProcessor {
  constructor() {
    super()
    this.buf = []
    this.targetRate = 16000
    this.acc = 0
  }

  process(inputs) {
    const ch = inputs[0] && inputs[0][0]
    if (!ch) return true

    const ratio = sampleRate / this.targetRate

    for (let i = 0; i < ch.length; i++) {
      this.acc += 1
      if (this.acc >= ratio) {
        this.acc -= ratio
        // Clamp and convert to Int16
        const s = Math.max(-1, Math.min(1, ch[i]))
        this.buf.push(s < 0 ? s * 0x8000 : s * 0x7fff)
      }
    }

    // Post 320-sample frames (20 ms at 16 kHz)
    while (this.buf.length >= 320) {
      const frame = new Int16Array(this.buf.splice(0, 320))
      this.port.postMessage(frame.buffer, [frame.buffer])
    }

    return true
  }
}

registerProcessor('capture', CaptureProcessor)
