import { CheckCircle, XCircle, Clock } from 'lucide-react'
import { useVoice } from '../hooks/useVoice'

export default function PendingApprovalCard() {
  const { pendingCards, busyTokens, approvePending, rejectPending } = useVoice()

  if (pendingCards.length === 0) return null

  return (
    <div className="space-y-3">
      {pendingCards.map((card) => (
        <div
          key={card.token}
          className="border-2 border-yellow-300 bg-yellow-50 rounded-xl p-4"
        >
          <div className="flex items-start gap-2 mb-3">
            <Clock className="w-4 h-4 text-yellow-600 mt-0.5 flex-shrink-0" />
            <div>
              <div className="text-xs font-semibold text-yellow-700 uppercase tracking-wide mb-1">
                Pending {card.action_type}
              </div>
              <div className="text-sm text-gray-800 font-medium">{card.summary}</div>
            </div>
          </div>
          <div className="flex gap-2">
            <button
              disabled={busyTokens.includes(card.token)}
              onClick={() => approvePending(card.token)}
              className="flex-1 flex items-center justify-center gap-1.5 bg-green-500 hover:bg-green-600 text-white text-sm font-semibold py-2 px-3 rounded-lg transition-colors disabled:opacity-50"
            >
              <CheckCircle className="w-4 h-4" />
              Approve
            </button>
            <button
              disabled={busyTokens.includes(card.token)}
              onClick={() => rejectPending(card.token)}
              className="flex-1 flex items-center justify-center gap-1.5 bg-red-500 hover:bg-red-600 text-white text-sm font-semibold py-2 px-3 rounded-lg transition-colors disabled:opacity-50"
            >
              <XCircle className="w-4 h-4" />
              Reject
            </button>
          </div>
        </div>
      ))}
    </div>
  )
}
