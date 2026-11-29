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
  lastLatencyMs: number | null
  start: () => void
  stop: () => void
  approvePending: (token: string) => void
  rejectPending: (token: string) => void
}

const VoiceContext = createContext<VoiceContextValue | null>(null)

export function VoiceProvider({ children }: { children: React.ReactNode }) {
  const [state, setState] = useState<VoiceState>('idle')
  const [transcripts, setTranscripts] = useState<TranscriptEntry[]>([])
  const [lastToolResult, setLastToolResult] = useState<ToolResult | null>(null)
  const [pendingCards, setPendingCards] = useState<PendingCard[]>([])
  const [lastLatencyMs, setLastLatencyMs] = useState<number | null>(null)
  const clientRef = useRef<VoiceClient | null>(null)
  const queryClient = useQueryClient()

  // SSE for dashboard live updates
  useEffect(() => {
    const es = new EventSource('/events')
    es.onmessage = (e) => {
      try {
        const msg = JSON.parse(e.data)
        if (msg.type === 'pending_created') {
          setPendingCards(prev => [
            { token: msg.token, summary: msg.summary, action_type: msg.action_type },
            ...prev.filter(c => c.token !== msg.token),
          ])
        } else if (msg.type === 'committed' || msg.type === 'cancelled') {
          setPendingCards(prev => prev.filter(c => c.token !== msg.token))
          queryClient.invalidateQueries()
        } else if (msg.type === 'stock_changed') {
          queryClient.invalidateQueries({ queryKey: ['products'] })
        }
      } catch { /* ignore parse errors */ }
    }
    return () => es.close()
  }, [queryClient])

  const start = useCallback(() => {
    if (clientRef.current) return
    const client = new VoiceClient({
      onStateChange: setState,
      onTranscript: (entry) => setTranscripts(prev => [...prev.slice(-49), entry]),
      onToolResult: (result) => {
        setLastToolResult(result)
        queryClient.invalidateQueries()
      },
      onError: (msg) => console.error('Voice error:', msg),
      onLatency: (ms) => setLastLatencyMs(ms),
    })
    clientRef.current = client
    client.start()
  }, [queryClient])

  const stop = useCallback(() => {
    clientRef.current?.stop()
    clientRef.current = null
  }, [])

  const approvePending = useCallback((token: string) => {
    clientRef.current?.sendControl({ type: 'approve', token })
  }, [])

  const rejectPending = useCallback((token: string) => {
    clientRef.current?.sendControl({ type: 'reject', token })
  }, [])

  useEffect(() => () => { clientRef.current?.destroy() }, [])

  return (
    <VoiceContext.Provider value={{
      state, transcripts, lastToolResult, pendingCards,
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
