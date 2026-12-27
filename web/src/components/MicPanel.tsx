import { Mic, MicOff, Loader2 } from 'lucide-react'
import { useVoice } from '../hooks/useVoice'
import clsx from 'clsx'

const STATE_LABELS: Record<string, string> = {
  idle: 'Tap to start',
  connecting: 'Connecting…',
  listening: 'Listening…',
  thinking: 'Processing…',
  speaking: 'Speaking…',
  error: 'Error — tap to retry',
}

const STATE_COLORS: Record<string, string> = {
  idle: 'bg-gray-100 text-gray-700',
  connecting: 'bg-yellow-50 text-yellow-700',
  listening: 'bg-green-50 text-green-700',
  thinking: 'bg-blue-50 text-blue-700',
  speaking: 'bg-brand-50 text-brand-700',
  error: 'bg-red-50 text-red-700',
}

export default function MicPanel() {
  const { state, start, stop, transcripts, lastLatencyMs, error } = useVoice()
  const isActive = state !== 'idle' && state !== 'error'

  const handleToggle = () => {
    if (isActive) stop()
    else start()
  }

  return (
    <div className="card">
      <div className="flex items-center justify-between mb-3">
        <h2 className="font-semibold text-gray-800">Voice Assistant</h2>
        {lastLatencyMs !== null && (
          <span className="text-xs bg-blue-100 text-blue-700 px-2 py-0.5 rounded-full flash">
            {lastLatencyMs}ms
          </span>
        )}
      </div>

      {/* Big mic button */}
      <div className="flex flex-col items-center gap-3 py-4">
        <button
          onClick={handleToggle}
          className={clsx(
            'w-20 h-20 rounded-full flex items-center justify-center transition-all shadow-md',
            state === 'listening' && 'bg-brand-500 text-white mic-pulse',
            state === 'thinking' && 'bg-blue-500 text-white',
            state === 'speaking' && 'bg-brand-600 text-white',
            state === 'connecting' && 'bg-yellow-400 text-white',
            (state === 'idle' || state === 'error') && 'bg-gray-200 text-gray-600 hover:bg-gray-300',
          )}
          aria-label={isActive ? 'Stop voice session' : 'Start voice session'}
        >
          {state === 'connecting' || state === 'thinking' ? (
            <Loader2 className="w-8 h-8 animate-spin" />
          ) : isActive ? (
            <Mic className="w-8 h-8" />
          ) : (
            <MicOff className="w-8 h-8" />
          )}
        </button>

        <span className={clsx('text-sm font-medium px-3 py-1 rounded-full', STATE_COLORS[state])}>
          {STATE_LABELS[state]}
        </span>
      </div>

      {error && <p role="alert" className="text-sm text-red-700 bg-red-50 rounded-lg p-3 mb-2">{error}</p>}

      {/* Live transcript */}
      <div className="border-t pt-3 mt-2">
        <div className="text-xs text-gray-500 mb-2 font-medium">Live Transcript</div>
        <div className="space-y-2 max-h-48 overflow-y-auto">
          {transcripts.length === 0 && (
            <p className="text-xs text-gray-400 italic">Start talking to see transcript here…</p>
          )}
          {[...transcripts].reverse().map((t, i) => (
            <div
              key={i}
              className={clsx(
                'text-xs rounded-lg px-3 py-2',
                t.role === 'user'
                  ? 'bg-blue-50 text-blue-900 ml-4'
                  : 'bg-gray-50 text-gray-800 mr-4',
              )}
            >
              <span className="font-semibold">
                {t.role === 'user' ? 'You: ' : 'MandiMitra: '}
              </span>
              {t.text}
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
