/**
 * PCM 16-bit audio player at 24 kHz.
 * Queues AudioBuffers and plays them gaplessly.
 * Flushed immediately on interruption.
 */
export class PCMPlayer {
  private ctx: AudioContext | null = null
  private nextStartTime = 0
  private scheduledSources: AudioBufferSourceNode[] = []
  private readonly sampleRate = 24000

  private getCtx(): AudioContext {
    if (!this.ctx || this.ctx.state === 'closed') {
      this.ctx = new AudioContext({ sampleRate: this.sampleRate })
      this.nextStartTime = this.ctx.currentTime
    }
    return this.ctx
  }

  enqueue(pcm16Data: ArrayBuffer): void {
    const ctx = this.getCtx()
    const int16 = new Int16Array(pcm16Data)
    const float32 = new Float32Array(int16.length)
    for (let i = 0; i < int16.length; i++) {
      float32[i] = int16[i] / (int16[i] < 0 ? 0x8000 : 0x7fff)
    }

    const buffer = ctx.createBuffer(1, float32.length, this.sampleRate)
    buffer.copyToChannel(float32, 0)

    const source = ctx.createBufferSource()
    source.buffer = buffer
    source.connect(ctx.destination)

    const startAt = Math.max(ctx.currentTime, this.nextStartTime)
    source.start(startAt)
    this.nextStartTime = startAt + buffer.duration

    this.scheduledSources.push(source)
    source.onended = () => {
      this.scheduledSources = this.scheduledSources.filter(s => s !== source)
    }
  }

  flush(): void {
    // Stop all scheduled playback immediately (barge-in)
    for (const src of this.scheduledSources) {
      try { src.stop() } catch { /* already ended */ }
    }
    this.scheduledSources = []
    if (this.ctx) {
      this.nextStartTime = this.ctx.currentTime
    }
  }

  async resume(): Promise<void> {
    const ctx = this.getCtx()
    if (ctx.state === 'suspended') {
      await ctx.resume()
    }
  }

  destroy(): void {
    this.flush()
    this.ctx?.close()
    this.ctx = null
  }
}
