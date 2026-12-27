import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'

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
  submitCommand: (text: string) => Promise<void>
  approvePending: (token: string) => void
  rejectPending: (token: string) => void
}

const VoiceContext = createContext<VoiceContextValue | null>(null)
const localVoice = () => {
  if (!('speechSynthesis' in window)) return undefined
  const voices = window.speechSynthesis.getVoices().filter(voice => voice.localService)
  return voices.find(voice => voice.lang.toLowerCase().startsWith('en-in'))
    ?? voices.find(voice => voice.lang.toLowerCase().startsWith('en'))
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
  const [canSpeak, setCanSpeak] = useState(false)
  const [readAloud, setReadAloud] = useState(false)
  const busyRef = useRef(false)
  const approvalRefs = useRef(new Set<string>())
  const queryClient = useQueryClient()
  const append = useCallback((role: TranscriptEntry['role'], text: string) => {
    setTranscripts(prev => [...prev.slice(-49), { role, text, ts: Date.now() }])
  }, [])
  const speak = useCallback((text: string) => {
    if (!readAloud) return
    const voice = localVoice()
    if (!voice) return
    const utterance = new SpeechSynthesisUtterance(text)
    utterance.voice = voice
    utterance.lang = voice.lang
    window.speechSynthesis.cancel()
    window.speechSynthesis.speak(utterance)
  }, [readAloud])

  useEffect(() => {
    if (!('speechSynthesis' in window)) return
    const update = () => setCanSpeak(Boolean(localVoice()))
    update()
    window.speechSynthesis.addEventListener('voiceschanged', update)
    return () => {
      window.speechSynthesis.removeEventListener('voiceschanged', update)
      window.speechSynthesis.cancel()
    }
  }, [])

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
      append('assistant', data.reply)
      speak(data.reply)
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
      const message = receiptMessage(action, result)
      append('assistant', message)
      speak(message)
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
      busy, busyTokens, readAloud, canSpeak, setReadAloud, submitCommand, approvePending, rejectPending }}>
      {children}
    </VoiceContext.Provider>
  )
}

export function useVoice(): VoiceContextValue {
  const ctx = useContext(VoiceContext)
  if (!ctx) throw new Error('useVoice must be used inside VoiceProvider')
  return ctx
}
