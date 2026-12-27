import { useQuery } from '@tanstack/react-query'
import MicPanel from '../components/MicPanel'
import PendingApprovalCard from '../components/PendingApprovalCard'
import { TrendingUp, AlertTriangle, Users, Package } from 'lucide-react'

function fmt(rupees: number) {
  return `₹${rupees.toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}

export default function Dashboard() {
  const { data: summary } = useQuery({
    queryKey: ['summary'],
    queryFn: () => fetch('/api/summary').then(r => r.json()),
    refetchInterval: 15000,
  })

  const { data: products } = useQuery({
    queryKey: ['products'],
    queryFn: () => fetch('/api/products').then(r => r.json()),
  })

  const { data: metrics } = useQuery({
    queryKey: ['metrics'],
    queryFn: () => fetch('/api/metrics').then(r => r.json()),
    refetchInterval: 10000,
  })

  const lowStockCount = products?.filter((p: any) => p.low_stock).length ?? 0

  return (
    <div className="p-6">
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-gray-900">Dashboard</h1>
        <p className="text-sm text-gray-500 mt-1">
          {new Date().toLocaleDateString('en-IN', { weekday: 'long', year: 'numeric', month: 'long', day: 'numeric' })}
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left: Voice + Pending */}
        <div className="space-y-4">
          <MicPanel />
          <PendingApprovalCard />
        </div>

        {/* Middle: Today's stats */}
        <div className="lg:col-span-2 space-y-4">
          {/* KPI row */}
          <div className="grid grid-cols-2 gap-4">
            <div className="card">
              <div className="flex items-center gap-2 text-gray-500 text-xs mb-1">
                <TrendingUp className="w-3.5 h-3.5" />
                Today's Sales
              </div>
              <div className="text-2xl font-bold text-gray-900">
                {summary ? fmt(summary.total_rupees) : '—'}
              </div>
              <div className="text-xs text-gray-500 mt-1">
                {summary?.num_bills ?? 0} bills · Cash {summary ? fmt(summary.cash_rupees) : '—'}
              </div>
            </div>

            <div className="card">
              <div className="flex items-center gap-2 text-gray-500 text-xs mb-1">
                <Users className="w-3.5 h-3.5" />
                Udhaar Given / Repaid
              </div>
              <div className="text-2xl font-bold text-orange-600">
                {summary ? fmt(summary.credit_rupees) : '—'}
              </div>
              <div className="text-xs text-gray-500 mt-1">
                Repaid {summary ? fmt(summary.repayments_rupees) : '—'}
              </div>
            </div>

            <div className="card">
              <div className="flex items-center gap-2 text-gray-500 text-xs mb-1">
                <Package className="w-3.5 h-3.5" />
                Low Stock Items
              </div>
              <div className={`text-2xl font-bold ${lowStockCount > 0 ? 'text-red-600' : 'text-green-600'}`}>
                {lowStockCount}
              </div>
              <div className="text-xs text-gray-500 mt-1">need reorder</div>
            </div>

            <div className="card">
              <div className="flex items-center gap-2 text-gray-500 text-xs mb-1">
                <AlertTriangle className="w-3.5 h-3.5" />
                Voice Response Latency
              </div>
              <div className="text-2xl font-bold text-gray-900">
                {metrics?.voice_latency?.median_ms != null
                  ? `${Math.round(metrics.voice_latency.median_ms)}ms`
                  : '—'}
              </div>
              <div className="text-xs text-gray-500 mt-1">
                p95: {metrics?.voice_latency?.p95_ms != null ? `${Math.round(metrics.voice_latency.p95_ms)}ms` : '—'}
              </div>
            </div>
          </div>

          {/* Top selling items */}
          {summary?.top_items?.length > 0 && (
            <div className="card">
              <h3 className="font-semibold text-gray-800 mb-3 text-sm">Top Items Today</h3>
              <div className="divide-y">
                {summary.top_items.map((item: any, i: number) => (
                  <div key={i} className="flex items-center justify-between py-2">
                    <div>
                      <span className="text-sm font-medium">{item.name}</span>
                      <span className="text-xs text-gray-500 ml-2">
                        {item.total_qty} {item.unit}
                      </span>
                    </div>
                    <span className="text-sm font-semibold text-gray-700">{fmt(item.total_rupees)}</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Low stock alert */}
          {summary?.low_stock?.length > 0 && (
            <div className="card border-red-200">
              <h3 className="font-semibold text-red-700 mb-3 text-sm flex items-center gap-1">
                <AlertTriangle className="w-4 h-4" />
                Low Stock Alert
              </h3>
              <div className="grid grid-cols-2 gap-2">
                {summary.low_stock.slice(0, 6).map((item: any, i: number) => (
                  <div key={i} className="bg-red-50 rounded-lg px-3 py-2">
                    <div className="text-xs font-semibold text-red-800">{item.name}</div>
                    <div className="text-xs text-red-600">
                      {item.stock_qty} {item.unit} left
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Metrics */}
          {metrics && (
            <div className="card">
              <h3 className="font-semibold text-gray-800 mb-3 text-sm">System Metrics (24h)</h3>
              <div className="grid grid-cols-3 gap-4 text-center">
                <div>
                  <div className="text-lg font-bold text-gray-900">
                    {metrics.completion_rate != null
                      ? `${(metrics.completion_rate * 100).toFixed(0)}%`
                      : '—'}
                  </div>
                  <div className="text-xs text-gray-500">Completion Rate</div>
                </div>
                <div>
                  <div className="text-lg font-bold text-gray-900">
                    {metrics.verification_rate != null
                      ? `${(metrics.verification_rate * 100).toFixed(0)}%`
                      : '—'}
                  </div>
                  <div className="text-xs text-gray-500">Verified</div>
                </div>
                <div>
                  <div className="text-lg font-bold text-gray-900">
                    {metrics.latency?.total_calls ?? 0}
                  </div>
                  <div className="text-xs text-gray-500">Tool Calls</div>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
