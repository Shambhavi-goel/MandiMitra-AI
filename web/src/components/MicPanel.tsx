import { useEffect, useRef, useState } from 'react'
import { Mic, Square, Loader2, Send, Volume2, ShieldCheck, Keyboard } from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import { useVoice } from '../hooks/useVoice'

const MAX_RECORD_MS = 15000
const EXAMPLES = ['Stock of rice', 'चावल का स्टॉक कितना है?', 'Aaj kitni sale hui?', 'Reorder mustard oil', 'Repay 300 for Suresh Kumar', 'Sell 2 kg rice to Ramesh Kumar', "Today's summary"]

export default function MicPanel() {
  const { submitCommand, busy, transcripts, lastLatencyMs, error, canSpeak, readAloud, setReadAloud,
    lastHindiReply, speechError, replayLastReply, stopSpeech, lastToolResult } = useVoice()
  const [draft, setDraft] = useState('')
  const [recording, setRecording] = useState(false)
  const [starting, setStarting] = useState(false)
  const [transcribing, setTranscribing] = useState(false)
  const [recordError, setRecordError] = useState<string | null>(null)
  const [language, setLanguage] = useState('auto')
  const [isTranscript, setIsTranscript] = useState(false)
  const [transcriptLanguage, setTranscriptLanguage] = useState<string | null>(null)
  const recorder = useRef<MediaRecorder | null>(null)
  const streamRef = useRef<MediaStream | null>(null)
  const timer = useRef<number | undefined>(undefined)
  const mounted = useRef(true)

  const status = useQuery({
    queryKey: ['offline-assistant-status'],
    queryFn: async () => {
      const res = await fetch('/api/assistant/status')
      if (!res.ok) throw new Error('Assistant status unavailable')
      return res.json() as Promise<{ speech_ready: boolean; mode: string; speech_model?: string }>
    },
    refetchInterval: 5000,
  })

  const releaseMic = () => {
    window.clearTimeout(timer.current)
    streamRef.current?.getTracks().forEach(track => track.stop())
    streamRef.current = null
    recorder.current = null
  }

  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
      const active = recorder.current
      if (active?.state === 'recording') active.stop()
      releaseMic()
    }
  }, [])

  const startRecording = async () => {
    if (starting || recording || transcribing || busy) return
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
      setRecordError('Microphone recording is unavailable in this browser. You can type instead.')
      return
    }
    setStarting(true)
    setRecordError(null)
    stopSpeech()
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true } })
      if (!mounted.current) { stream.getTracks().forEach(track => track.stop()); return }
      streamRef.current = stream
      const type = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4'].find(value => MediaRecorder.isTypeSupported(value))
      const active = new MediaRecorder(stream, type ? { mimeType: type } : undefined)
      recorder.current = active
      const chunks: Blob[] = []
      active.ondataavailable = event => { if (event.data.size) chunks.push(event.data) }
      active.onerror = () => {
        setRecordError('Recording failed. Try typing your command instead.')
        if (active.state === 'recording') active.stop()
        releaseMic()
        setRecording(false)
      }
      active.onstop = async () => {
        releaseMic()
        if (!mounted.current) return
        setRecording(false)
        setTranscribing(true)
        try {
          const audio = new Blob(chunks, { type: active.mimeType || 'application/octet-stream' })
          if (!audio.size) throw new Error('No audio was recorded.')
          const response = await fetch(`/api/assistant/transcribe?language=${encodeURIComponent(language)}`, {
            method: 'POST', headers: { 'Content-Type': audio.type }, body: audio,
          })
          const result = await response.json()
          if (!response.ok) throw new Error(typeof result.detail === 'string' ? result.detail : 'Transcription failed')
          if (mounted.current) {
            setDraft(result.text)
            setIsTranscript(true)
            setTranscriptLanguage(result.language === 'hi' ? 'Hindi' : result.language === 'en' ? 'English' : result.language)
          }
        } catch (err) {
          if (mounted.current) setRecordError(err instanceof Error ? err.message : 'Transcription failed')
        } finally {
          if (mounted.current) setTranscribing(false)
        }
      }
      active.start(250)
      setRecording(true)
      timer.current = window.setTimeout(() => { if (active.state === 'recording') active.stop() }, MAX_RECORD_MS)
    } catch (err) {
      releaseMic()
      setRecordError(err instanceof Error ? err.message : 'Microphone permission unavailable')
    } finally {
      if (mounted.current) setStarting(false)
    }
  }

  const send = async (event: React.FormEvent) => {
    event.preventDefault()
    if (!draft.trim() || busy || recording || transcribing) return
    const text = draft
    setDraft('')
    setIsTranscript(false)
    setTranscriptLanguage(null)
    setRecordError(null)
    await submitCommand(text)
  }

  const microphoneReady = status.data?.speech_ready === true
  return (
    <section className="card">
      <div className="flex items-center justify-between gap-2 mb-2">
        <h2 className="font-semibold text-gray-800">Local Assistant</h2>
        <span className="inline-flex items-center gap-1 text-xs text-green-800 bg-green-50 rounded-full px-2 py-1"><ShieldCheck size={13}/> Offline</span>
      </div>
      <p className="text-xs text-gray-500">Speak or type a retail command. Review any transaction before approving it.</p>

      <div className="flex flex-col items-center gap-2 py-4">
        <button
          type="button"
          disabled={!microphoneReady || starting || transcribing || busy}
          onClick={() => recording ? recorder.current?.stop() : void startRecording()}
          className={`w-16 h-16 rounded-full flex items-center justify-center text-white transition-colors disabled:opacity-40 ${recording ? 'bg-red-600 mic-pulse' : 'bg-brand-500 hover:bg-brand-600'}`}
          aria-label={recording ? 'Stop recording' : 'Start recording'}
        >
          {starting || transcribing ? <Loader2 className="animate-spin" /> : recording ? <Square size={24} /> : <Mic size={28}/>}
        </button>
        <span className="text-xs font-medium text-gray-600">{recording ? 'Recording… tap to finish' : transcribing ? 'Transcribing locally…' : starting ? 'Opening microphone…' : microphoneReady ? 'Tap to record (up to 15 seconds)' : 'Microphone setup pending'}</span>
        <span className="text-xs text-gray-500">{status.data?.speech_model ?? 'Local Whisper'}{microphoneReady ? ' · model files ready' : ''}</span>
        <label className="flex items-center gap-2 text-xs text-gray-600">
          Speech language
          <select value={language} disabled={recording || transcribing} onChange={e=>setLanguage(e.target.value)} className="border rounded-md p-1 bg-white">
            <option value="auto">Auto (Hindi / English / Hinglish)</option><option value="hi">Hindi</option><option value="en">English</option>
          </select>
        </label>
        {!microphoneReady && <p className="text-xs text-gray-500 text-center">{status.isError ? 'Could not check speech model status. Refresh or sign in again.' : 'Prepare the local model with docker compose exec api python -m app.voice.prepare_model. Typed commands work immediately.'}</p>}
      </div>

      <form onSubmit={send} className="space-y-2">
        <label htmlFor="command" className="flex items-center gap-2 text-xs font-semibold text-gray-700"><Keyboard size={14}/>{isTranscript ? 'Review and correct transcript' : 'Type a command'}</label>
        <textarea id="command" value={draft} onChange={e=>setDraft(e.target.value)} maxLength={600} rows={3}
          placeholder="e.g. चावल कितना बचा है?"
          className="w-full border border-gray-200 rounded-lg px-3 py-2 text-sm resize-y focus:ring-2 focus:ring-orange-400 outline-none disabled:opacity-60"
          disabled={busy || recording || transcribing} />
        {isTranscript && <p className="text-xs text-gray-500">Transcription language: {transcriptLanguage ?? 'unknown'}. Check the item, quantity, customer and amount before sending.</p>}
        <button type="submit" disabled={!draft.trim() || busy || recording || transcribing}
          className="flex items-center justify-center gap-2 bg-brand-500 hover:bg-brand-600 disabled:opacity-40 text-white font-medium text-sm w-full py-2 rounded-lg">
          {busy ? <Loader2 className="animate-spin" size={16}/> : <Send size={16}/>} {isTranscript ? 'Send reviewed command' : 'Send command'}
        </button>
      </form>
      <div className="flex flex-wrap gap-1.5 mt-3">
        {EXAMPLES.map(example => <button key={example} onClick={()=>{setDraft(example);setIsTranscript(false);setTranscriptLanguage(null)}} disabled={busy || recording || transcribing}
          className="text-xs bg-gray-100 hover:bg-gray-200 rounded-md px-2 py-1 text-gray-700 disabled:opacity-50">{example}</button>)}
      </div>

      <label className="flex items-center gap-2 text-xs text-gray-600 mt-3">
        <input type="checkbox" checked={readAloud} disabled={!canSpeak} onChange={e=>setReadAloud(e.target.checked)}/>
        <Volume2 size={14}/> हिंदी में जवाब सुनें (Hindi voice)
      </label>
      {!canSpeak && <p className="text-xs text-gray-400 ml-5">Hindi audio is not ready. Rebuild the API image; Hindi text replies still work.</p>}
      {lastHindiReply && <button type="button" disabled={!canSpeak || recording || transcribing} onClick={replayLastReply}
        className="mt-2 flex items-center gap-2 text-xs font-medium text-brand-600 disabled:opacity-40">
        <Volume2 size={14}/> Replay Hindi reply
      </button>}
      {speechError && <p className="text-xs text-amber-700 mt-2" role="status">{speechError}</p>}
      {lastToolResult?.tool === 'get_stock' && lastToolResult.result.status === 'ambiguous' &&
        Array.isArray(lastToolResult.result.candidates) && (
          <div className="mt-3 rounded-lg bg-gray-50 p-2 space-y-2">
            <p className="text-xs font-medium text-gray-700">Choose the product you meant:</p>
            {lastToolResult.result.candidates.map((candidate: { name: string }) =>
              <button type="button" key={candidate.name} disabled={busy || recording || transcribing}
                onClick={() => {setDraft(`Stock of ${candidate.name}`); setIsTranscript(false); setTranscriptLanguage(null)}}
                className="block text-left text-xs text-brand-600 hover:underline disabled:opacity-40">{candidate.name}</button>
            )}
          </div>
        )}
      {(recordError || error) && <p role="alert" className="text-sm text-red-700 bg-red-50 rounded-lg p-3 mt-3">{recordError || error}</p>}

      <div className="border-t pt-3 mt-4">
        <div className="flex justify-between text-xs text-gray-500 mb-2 font-medium">
          <span>Conversation</span>{lastLatencyMs !== null && <span>Command: {lastLatencyMs} ms</span>}
        </div>
        <div className="space-y-2 max-h-64 overflow-y-auto" aria-live="polite">
          {transcripts.length === 0 && <p className="text-xs text-gray-400">Your commands and replies appear here.</p>}
          {[...transcripts].reverse().map((entry,i) => (
            <div key={`${entry.ts}-${i}`} className={`text-xs rounded-lg px-3 py-2 break-words ${entry.role === 'user' ? 'bg-blue-50 text-blue-900 ml-4' : 'bg-gray-50 text-gray-800 mr-4'}`}>
              <span className="font-semibold">{entry.role === 'user' ? 'You: ' : 'MandiMitra: '}</span>{entry.text}
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}
