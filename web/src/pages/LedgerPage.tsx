import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'

function fmt(paise: number) {
  return `₹${(paise / 100).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}

export default function LedgerPage() {
  const [selected, setSelected] = useState<number | null>(null)

  const { data: customers } = useQuery({
    queryKey: ['customers'],
    queryFn: () => fetch('/api/customers').then(r => r.json()),
    refetchInterval: 10000,
  })

  const { data: ledger } = useQuery({
    queryKey: ['ledger', selected],
    queryFn: () =>
      selected
        ? fetch(`/api/customers/${selected}/ledger`).then(r => r.json())
        : Promise.resolve([]),
    enabled: !!selected,
  })

  return (
    <div className="p-6">
      <h1 className="text-2xl font-bold text-gray-900 mb-6">Customer Ledger (Udhaar)</h1>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Customer list */}
        <div className="card overflow-hidden p-0">
          <div className="px-4 py-3 border-b bg-gray-50">
            <span className="font-semibold text-gray-700 text-sm">Customers</span>
          </div>
          <div className="divide-y">
            {customers?.map((c: any) => (
              <button
                key={c.id}
                onClick={() => setSelected(c.id)}
                className={`w-full text-left px-4 py-3 hover:bg-gray-50 transition-colors ${
                  selected === c.id ? 'bg-brand-50 border-l-2 border-brand-500' : ''
                }`}
              >
                <div className="flex items-center justify-between">
                  <div>
                    <div className="font-medium text-sm text-gray-900">{c.name}</div>
                    <div className="text-xs text-gray-500">{c.locality ?? '—'}</div>
                  </div>
                  <div className="text-right">
                    <div className={`font-semibold text-sm ${
                      c.balance_paise > 0 ? 'text-orange-600' : 'text-green-600'
                    }`}>
                      {fmt(c.balance_paise)}
                    </div>
                    <div className="text-xs text-gray-400">
                      limit {fmt(c.credit_limit_paise)}
                    </div>
                  </div>
                </div>
                {c.balance_paise > c.credit_limit_paise * 0.8 && (
                  <div className="mt-1">
                    <span className="badge-red text-xs">Near limit</span>
                  </div>
                )}
              </button>
            ))}
          </div>
        </div>

        {/* Ledger entries */}
        <div className="card overflow-hidden p-0">
          <div className="px-4 py-3 border-b bg-gray-50">
            <span className="font-semibold text-gray-700 text-sm">
              {selected
                ? `Ledger: ${customers?.find((c: any) => c.id === selected)?.name}`
                : 'Select a customer'}
            </span>
          </div>
          {!selected && (
            <div className="p-6 text-sm text-gray-400 text-center">Click a customer to see their ledger</div>
          )}
          <div className="divide-y">
            {ledger?.map((e: any) => (
              <div key={e.id} className="px-4 py-3">
                <div className="flex items-center justify-between">
                  <span className={`badge text-xs ${e.kind === 'credit' ? 'badge-red' : 'badge-green'}`}>
                    {e.kind === 'credit' ? 'Udhaar' : 'Repayment'}
                  </span>
                  <span className="font-semibold text-sm">{fmt(e.amount_paise)}</span>
                </div>
                <div className="mt-1 flex justify-between text-xs text-gray-500">
                  <span>Balance after: {fmt(e.balance_after_paise)}</span>
                  <span>{new Date(e.created_at).toLocaleString('en-IN')}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
