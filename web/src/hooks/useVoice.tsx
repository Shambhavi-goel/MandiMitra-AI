import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react'
import { VoiceClient, VoiceState, TranscriptEntry, ToolResult } from '../audio/voiceClient'
import { useQueryClient } from '@tanstack/react-query'

interface PendingCard {
  token: string
  summary: string
  action_type: string
  expires_at?: string
}

interface VoiceContextValue {
  state: VoiceState
  transcripts: TranscriptEntry[]
  lastToolResult: ToolResult | null
  pendingCards: PendingCard[]
  error: string | null
  lastLatencyMs: number | null
  start: () => void
  stop: () => void
  approvePending: (token: string) => void
  rejectPending: (token: string) => void
}

const VoiceContext = createContext<VoiceContextValue | null>(null)

export function VoiceProvider({ children }: { children: React.ReactNode }) {
  const [error, setError] = useState<string | null>(null)
  const [state, setState] = useState<VoiceState>('idle')
  const [transcripts, setTranscripts] = useState<TranscriptEntry[]>([])
  const [lastToolResult, setLastToolResult] = useState<ToolResult | null>(null)
  const [pendingCards, setPendingCards] = useState<PendingCard[]>([])
  const [lastLatencyMs, setLastLatencyMs] = useState<number | null>(null)
  const clientRef = useRef<VoiceClient | null>(null)
  const queryClient = useQueryClient()

  // SSE for dashboard live updates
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
    return () => {
      disposed = true
      clearInterval(timer)
      es.close()
    }
  }, [queryClient])

  const start = useCallback(() => {
    if (clientRef.current && state !== 'idle' && state !== 'error') return
    clientRef.current?.destroy()
    setError(null)
    const client = new VoiceClient({
      onStateChange: setState,
      onTranscript: (entry) => setTranscripts(prev => [...prev.slice(-49), entry]),
      onToolResult: (result) => {
        setLastToolResult(result)
        queryClient.invalidateQueries()
      },
      onError: setError,
      onLatency: (ms) => setLastLatencyMs(ms),
    })
    clientRef.current = client
    client.start()
  }, [queryClient, state])

  const stop = useCallback(() => {
    clientRef.current?.stop()
    clientRef.current = null
  }, [])

  const submitApproval = useCallback(async (token: string, action: 'confirm' | 'cancel') => {
    setError(null)
    try {
      const response = await fetch(`/api/pending/${encodeURIComponent(token)}/${action}`, { method: 'POST' })
      const result = await response.json()
      if (!response.ok) throw new Error(result.detail ?? 'Approval failed')
      setLastToolResult({ tool: action, result })
      setPendingCards(prev => prev.filter(card => card.token !== token))
      queryClient.invalidateQueries()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Approval failed')
    }
  }, [queryClient])

  const approvePending = useCallback((token: string) => { void submitApproval(token, 'confirm') }, [submitApproval])
  const rejectPending = useCallback((token: string) => { void submitApproval(token, 'cancel') }, [submitApproval])

  useEffect(() => () => { clientRef.current?.destroy() }, [])

  return (
    <VoiceContext.Provider value={{
      state, error, transcripts, lastToolResult, pendingCards,
      lastLatencyMs, start, stop, approvePending, rejectPending,
    }}>
      {children}
    </VoiceContext.Provider>
  )
}

export function useVoice(): VoiceContextValue {
  const ctx = useContext(VoiceContext)
  if (!ctx) throw new Error('useVoice must be used inside VoiceProvider')
  return ctx
}
