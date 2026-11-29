import { useQuery } from '@tanstack/react-query'
import { CheckCircle, XCircle, AlertCircle, Clock } from 'lucide-react'

const STATUS_ICONS: Record<string, React.ReactNode> = {
  ok: <CheckCircle className="w-4 h-4 text-green-500" />,
  rejected: <XCircle className="w-4 h-4 text-red-500" />,
  error: <AlertCircle className="w-4 h-4 text-red-500" />,
  ambiguous: <Clock className="w-4 h-4 text-yellow-500" />,
}

export default function ActionLog() {
  const { data: actions, isLoading } = useQuery({
    queryKey: ['actions'],
    queryFn: () => fetch('/api/actions?limit=100').then(r => r.json()),
    refetchInterval: 5000,
  })

  return (
    <div className="p-6">
      <h1 className="text-2xl font-bold text-gray-900 mb-6">Action Log</h1>

      {isLoading && <div className="text-gray-500">Loading…</div>}

      <div className="card overflow-hidden p-0">
        <table className="w-full text-xs">
          <thead className="bg-gray-50 border-b">
            <tr>
              <th className="text-left px-4 py-3 font-semibold text-gray-700">Time</th>
              <th className="text-left px-4 py-3 font-semibold text-gray-700">Tool</th>
              <th className="text-left px-4 py-3 font-semibold text-gray-700">Status</th>
              <th className="text-left px-4 py-3 font-semibold text-gray-700">Verified</th>
              <th className="text-right px-4 py-3 font-semibold text-gray-700">Latency</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {actions?.map((a: any) => (
              <tr
                key={a.id}
                className={a.status === 'error' || a.status === 'rejected' ? 'bg-red-50' : 'hover:bg-gray-50'}
              >
                <td className="px-4 py-2.5 text-gray-500 whitespace-nowrap">
                  {new Date(a.created_at).toLocaleTimeString('en-IN')}
                </td>
                <td className="px-4 py-2.5 font-mono text-gray-800">{a.tool}</td>
                <td className="px-4 py-2.5">
                  <span className="flex items-center gap-1">
                    {STATUS_ICONS[a.status] ?? <Clock className="w-4 h-4 text-gray-400" />}
                    {a.status}
                  </span>
                </td>
                <td className="px-4 py-2.5">
                  {a.verified === true && <span className="text-green-600 font-medium">✓</span>}
                  {a.verified === false && <span className="text-red-600 font-medium">✗</span>}
                  {a.verified === null && <span className="text-gray-400">—</span>}
                </td>
                <td className="px-4 py-2.5 text-right font-mono">
                  {a.latency_ms != null ? `${a.latency_ms}ms` : '—'}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
