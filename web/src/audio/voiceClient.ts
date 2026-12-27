/**
 * VoiceClient: manages the WebSocket connection to the voice gateway,
 * audio capture via AudioWorklet, and playback via PCMPlayer.
 */
import { PCMPlayer } from './player'

export type VoiceState = 'idle' | 'connecting' | 'listening' | 'thinking' | 'speaking' | 'error'

export interface TranscriptEntry {
  role: 'user' | 'assistant'
  text: string
  ts: number
}

export interface ToolResult {
  tool: string
  result: Record<string, unknown>
}

export interface VoiceClientCallbacks {
  onStateChange: (state: VoiceState) => void
  onTranscript: (entry: TranscriptEntry) => void
  onToolResult: (result: ToolResult) => void
  onError: (msg: string) => void
  onLatency: (ms: number) => void
}

const WS_URL =
  typeof window !== 'undefined'
    ? `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws/voice`
    : 'ws://localhost:8000/ws/voice'

export class VoiceClient {
  private ws: WebSocket | null = null
  private mediaStream: MediaStream | null = null
  private audioCtx: AudioContext | null = null
  private workletNode: AudioWorkletNode | null = null
  private player = new PCMPlayer()
  private callbacks: VoiceClientCallbacks
  private userSpeechStartTs = 0
  private lastFirstAudioTs = 0

  constructor(callbacks: VoiceClientCallbacks) {
    this.callbacks = callbacks
  }

  async start(): Promise<void> {
    this.callbacks.onStateChange('connecting')

    try {
      await this.player.resume()

      this.mediaStream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
          channelCount: 1,
        },
      })

      this.ws = new WebSocket(WS_URL)
      this.ws.binaryType = 'arraybuffer'

      await new Promise<void>((resolve, reject) => {
        this.ws!.onopen = () => resolve()
        this.ws!.onerror = (e) => reject(new Error('WebSocket connection failed'))
      })

      this.ws.onmessage = (event) => this.handleMessage(event)
      this.ws.onclose = () => {
        this.callbacks.onStateChange('idle')
        this.stopCapture()
        this.player.flush()
      }
      this.ws.onerror = () => {
        this.callbacks.onError('WebSocket error')
        this.callbacks.onStateChange('error')
      }

      await this.startCapture()
      this.callbacks.onStateChange('listening')
    } catch (err) {
      this.callbacks.onError(String(err))
      this.callbacks.onStateChange('error')
      this.stop()
    }
  }

  private async startCapture(): Promise<void> {
    const nativeRate = this.mediaStream!.getAudioTracks()[0]
      .getSettings().sampleRate ?? 44100

    this.audioCtx = new AudioContext({ sampleRate: nativeRate })
    await this.audioCtx.audioWorklet.addModule(new URL('./worklet-capture.js', import.meta.url).href)

    this.workletNode = new AudioWorkletNode(this.audioCtx, 'capture')
    this.workletNode.port.onmessage = (e: MessageEvent<ArrayBuffer>) => {
      if (this.ws?.readyState === WebSocket.OPEN) {
        if (!this.userSpeechStartTs) this.userSpeechStartTs = Date.now()
        this.ws.send(e.data)
      }
    }

    const source = this.audioCtx.createMediaStreamSource(this.mediaStream!)
    source.connect(this.workletNode)
    this.workletNode.connect(this.audioCtx.destination) // silent output
  }

  private handleMessage(event: MessageEvent): void {
    if (event.data instanceof ArrayBuffer) {
      // Audio chunk from Gemini
      if (!this.lastFirstAudioTs) {
        this.lastFirstAudioTs = Date.now()
        if (this.userSpeechStartTs) {
          const latency = this.lastFirstAudioTs - this.userSpeechStartTs
          this.callbacks.onLatency(latency)
        }
        this.userSpeechStartTs = 0
        this.lastFirstAudioTs = 0
      }
      this.callbacks.onStateChange('speaking')
      this.player.enqueue(event.data)
      return
    }

    try {
      const msg = JSON.parse(event.data as string)

      if (msg.type === 'interrupted') {
        this.player.flush()
        this.callbacks.onStateChange('listening')
      } else if (msg.type === 'transcript') {
        this.callbacks.onTranscript({ role: msg.role, text: msg.text, ts: Date.now() })
        if (msg.role === 'assistant') {
          this.callbacks.onStateChange('speaking')
        } else {
          this.callbacks.onStateChange('thinking')
          this.userSpeechStartTs = this.userSpeechStartTs || Date.now()
        }
      } else if (msg.type === 'turn_complete') {
        this.callbacks.onStateChange('listening')
      } else if (msg.type === 'control_result') {
        this.callbacks.onToolResult({ tool: msg.action, result: msg.result })
      } else if (msg.type === 'tool_result') {
        this.callbacks.onToolResult({ tool: msg.tool, result: msg.result })
        this.callbacks.onStateChange('thinking')
      } else if (msg.type === 'error') {
        this.callbacks.onError(msg.message)
        this.callbacks.onStateChange('error')
      } else if (msg.type === 'pong') {
        // ignore
      }
    } catch {
      // Binary data already handled above; ignore parse errors
    }
  }

  sendControl(msg: object): void {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(msg))
    }
  }

  stop(): void {
    this.stopCapture()
    this.ws?.close()
    this.ws = null
    this.player.flush()
    this.callbacks.onStateChange('idle')
  }

  private stopCapture(): void {
    this.workletNode?.disconnect()
    this.workletNode = null
    this.audioCtx?.close()
    this.audioCtx = null
    this.mediaStream?.getTracks().forEach(t => t.stop())
    this.mediaStream = null
  }

  destroy(): void {
    this.stop()
    this.player.destroy()
  }
}
