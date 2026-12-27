import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'

interface PendingCard { token: string; summary: string; action_type: string; expires_at?: string }
interface TranscriptEntry { role: 'user' | 'assistant'; text: string; ts: number }
interface ToolResult { tool: string; result: Record<string, unknown> }
interface VoiceContextValue {
  transcripts: TranscriptEntry[]
  lastToolResult: ToolResult | null
  pendingCards: PendingCard[]
  error: string | null
  lastLatencyMs: number | null
  busy: boolean
  busyTokens: string[]
  readAloud: boolean
  canSpeak: boolean
  setReadAloud: (enabled: boolean) => void
  lastHindiReply: string | null
  speechError: string | null
  replayLastReply: () => void
  stopSpeech: () => void
  submitCommand: (text: string) => Promise<void>
  approvePending: (token: string) => void
  rejectPending: (token: string) => void
}

const VoiceContext = createContext<VoiceContextValue | null>(null)
const localVoice = () => {
  if (!('speechSynthesis' in window)) return undefined
  const voices = window.speechSynthesis.getVoices().filter(voice => voice.localService)
  return voices.find(voice => voice.lang.toLowerCase().replace('_', '-') === 'hi-in')
    ?? voices.find(voice => voice.lang.toLowerCase().split(/[-_]/)[0] === 'hi')
}
const receiptMessage = (action: 'confirm' | 'cancel', result: Record<string, unknown>) => {
  if (action === 'cancel') return 'Pending action rejected. No transaction was saved.'
  if (result.status !== 'committed' || result.verified !== true) return 'Transaction could not be verified. Check the action log.'
  const stock = Array.isArray(result.remaining_stock)
    ? result.remaining_stock.map(item => `${item.product}: ${item.qty} ${item.unit} left`).join('; ') : ''
  const amount = result.total_rupees ?? result.amount_rupees
  return `Approved and verified${amount !== undefined ? `: ₹${Number(amount).toLocaleString('en-IN')}` : ''}.${stock ? ` Remaining stock: ${stock}.` : ''}`
}

export function VoiceProvider({ children }: { children: React.ReactNode }) {
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [busyTokens, setBusyTokens] = useState<string[]>([])
  const [transcripts, setTranscripts] = useState<TranscriptEntry[]>([])
  const [lastToolResult, setLastToolResult] = useState<ToolResult | null>(null)
  const [pendingCards, setPendingCards] = useState<PendingCard[]>([])
  const [lastLatencyMs, setLastLatencyMs] = useState<number | null>(null)
  const [nativeHindiReady, setNativeHindiReady] = useState(false)
  const [readAloud, setReadAloudState] = useState(true)
  const [lastHindiReply, setLastHindiReply] = useState<string | null>(null)
  const [speechError, setSpeechError] = useState<string | null>(null)
  const playbackRef = useRef<HTMLAudioElement | null>(null)
  const playbackTextRef = useRef<string | null>(null)
  const audioUrlRef = useRef<string | null>(null)
  const speechRequest = useRef<AbortController | null>(null)
  const speechGeneration = useRef(0)
  const busyRef = useRef(false)
  const approvalRefs = useRef(new Set<string>())
  const queryClient = useQueryClient()
  const speechStatus = useQuery({
    queryKey: ['offline-assistant-status'],
    queryFn: async () => {
      const res = await fetch('/api/assistant/status')
      if (!res.ok) throw new Error('Assistant status unavailable')
      return res.json() as Promise<{ hindi_voice_ready?: boolean; speech_ready: boolean; speech_model?: string }>
    },
    refetchInterval: 5000,
  })
  const canSpeak = nativeHindiReady || speechStatus.data?.hindi_voice_ready === true
  const append = useCallback((role: TranscriptEntry['role'], text: string) => {
    setTranscripts(prev => [...prev.slice(-49), { role, text, ts: Date.now() }])
  }, [])
  const stopSpeech = useCallback(() => {
    speechGeneration.current += 1
    speechRequest.current?.abort()
    speechRequest.current = null
    if (playbackRef.current) {
      playbackRef.current.pause()
      playbackRef.current = null
    }
    playbackTextRef.current = null
    if (audioUrlRef.current) {
      URL.revokeObjectURL(audioUrlRef.current)
      audioUrlRef.current = null
    }
    if ('speechSynthesis' in window) window.speechSynthesis.cancel()
  }, [])

  const speak = useCallback((text: string, force = false) => {
    if (!readAloud && !force) return
    stopSpeech()
    setSpeechError(null)
    const generation = speechGeneration.current
    const current = () => generation === speechGeneration.current
    const fallback = async () => {
      if (!current()) return
      const controller = new AbortController()
      speechRequest.current = controller
      try {
        const response = await fetch('/api/assistant/speak', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ text }), signal: controller.signal,
        })
        if (!response.ok) throw new Error('Local Hindi audio is unavailable. Rebuild the API image or read the reply.')
        const blob = await response.blob()
        if (!current()) return
        const url = URL.createObjectURL(blob)
        audioUrlRef.current = url
        const player = new Audio(url)
        playbackRef.current = player
        playbackTextRef.current = text
        const cleanup = () => {
          if (audioUrlRef.current === url) {
            URL.revokeObjectURL(url)
            audioUrlRef.current = null
            playbackRef.current = null
            playbackTextRef.current = null
          }
        }
        player.onended = cleanup
        player.onerror = () => { cleanup(); if (current()) setSpeechError('Hindi audio could not be played. Try replaying the reply.') }
        try {
          await player.play()
        } catch {
          // Keep the prepared audio so Replay can call play() directly from
          // the next user gesture (without another asynchronous fetch).
          if (current()) setSpeechError('Browser blocked audio playback. Select Replay Hindi reply.')
        }
      } catch (err) {
        if (current() && !controller.signal.aborted) setSpeechError(err instanceof Error ? err.message : 'Hindi audio failed.')
      }
    }
    const voice = localVoice()
    if (voice) {
      const utterance = new SpeechSynthesisUtterance(text)
      utterance.voice = voice
      utterance.lang = 'hi-IN'
      utterance.onerror = () => { if (current()) void fallback() }
      window.speechSynthesis.speak(utterance)
    } else {
      void fallback()
    }
  }, [readAloud, stopSpeech])

  const setReadAloud = useCallback((enabled: boolean) => {
    setReadAloudState(enabled)
    if (!enabled) stopSpeech()
  }, [stopSpeech])
  const replayLastReply = useCallback(() => {
    if (!lastHindiReply) return
    if (playbackRef.current && playbackTextRef.current === lastHindiReply) {
      const player = playbackRef.current
      player.currentTime = 0
      setSpeechError(null)
      void player.play().catch(() => setSpeechError('Browser could not play the reply. Check your audio permissions.'))
    } else {
      speak(lastHindiReply, true)
    }
  }, [lastHindiReply, speak])

  useEffect(() => {
    const update = () => setNativeHindiReady(Boolean(localVoice()))
    update()
    if ('speechSynthesis' in window) window.speechSynthesis.addEventListener('voiceschanged', update)
    return () => {
      if ('speechSynthesis' in window) window.speechSynthesis.removeEventListener('voiceschanged', update)
      stopSpeech()
    }
  }, [stopSpeech])

  // SSE from backend, with polling fallback.
  useEffect(() => {
    let disposed = false
    const refreshPending = async () => {
      try {
        const response = await fetch('/api/pending')
        if (!response.ok) return
        const cards = await response.json() as PendingCard[]
        if (!disposed) setPendingCards(cards)
      } catch { /* retry on next poll */ }
    }
    void refreshPending()
    const timer = window.setInterval(refreshPending, 3000)
    const es = new EventSource('/events')
    es.onmessage = (e) => {
      try {
        const msg = JSON.parse(e.data)
        if (['pending_created', 'committed', 'cancelled', 'action_log'].includes(msg.type)) {
          void refreshPending()
          queryClient.invalidateQueries()
        } else if (msg.type === 'stock_changed') {
          queryClient.invalidateQueries({ queryKey: ['products'] })
        }
      } catch { /* ignore malformed event */ }
    }
    return () => { disposed = true; clearInterval(timer); es.close() }
  }, [queryClient])

  const submitCommand = useCallback(async (text: string) => {
    const command = text.trim()
    if (!command || busyRef.current) return
    busyRef.current = true
    setBusy(true)
    setError(null)
    append('user', command)
    const start = performance.now()
    try {
      const response = await fetch('/api/assistant/command', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text: command }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Command failed')
      const hindi = typeof data.reply_hi === 'string' ? data.reply_hi : null
      append('assistant', hindi ?? data.reply)
      setLastHindiReply(hindi)
      if (hindi) speak(hindi)
      setLastLatencyMs(Math.round(performance.now() - start))
      setLastToolResult({ tool: data.tool ?? 'clarify', result: data.result })
      if (data.result?.status === 'needs_confirmation') {
        setPendingCards(prev => [
          { token: data.result.token, summary: data.result.summary, action_type: data.tool.replace('propose_', '') },
          ...prev.filter(card => card.token !== data.result.token),
        ])
      }
      queryClient.invalidateQueries()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Command failed')
    } finally {
      busyRef.current = false
      setBusy(false)
    }
  }, [append, speak, queryClient])

  const submitApproval = useCallback(async (token: string, action: 'confirm' | 'cancel') => {
    if (approvalRefs.current.has(token)) return
    approvalRefs.current.add(token)
    setBusyTokens(prev => [...prev, token])
    setError(null)
    try {
      const response = await fetch(`/api/pending/${encodeURIComponent(token)}/${action}`, { method: 'POST' })
      const result = await response.json()
      if (!response.ok) throw new Error(result.detail ?? 'Approval failed')
      setLastToolResult({ tool: action, result })
      setPendingCards(prev => prev.filter(card => card.token !== token))
      queryClient.invalidateQueries()
      const hindi = typeof result.reply_hi === 'string' ? result.reply_hi : null
      const message = hindi ?? receiptMessage(action, result)
      append('assistant', message)
      setLastHindiReply(hindi)
      if (hindi) speak(hindi)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Approval failed')
    } finally {
      approvalRefs.current.delete(token)
      setBusyTokens(prev => prev.filter(value => value !== token))
    }
  }, [append, speak, queryClient])

  const approvePending = useCallback((token: string) => { void submitApproval(token, 'confirm') }, [submitApproval])
  const rejectPending = useCallback((token: string) => { void submitApproval(token, 'cancel') }, [submitApproval])

  return (
    <VoiceContext.Provider value={{ error, transcripts, lastToolResult, pendingCards, lastLatencyMs,
      busy, busyTokens, readAloud, canSpeak, setReadAloud, lastHindiReply, speechError, replayLastReply, stopSpeech,
      submitCommand, approvePending, rejectPending }}>
      {children}
    </VoiceContext.Provider>
  )
}

export function useVoice(): VoiceContextValue {
  const ctx = useContext(VoiceContext)
  if (!ctx) throw new Error('useVoice must be used inside VoiceProvider')
  return ctx
}
