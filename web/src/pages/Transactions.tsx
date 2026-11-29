import { useQuery } from '@tanstack/react-query'

function fmt(paise: number) {
  return `₹${(paise / 100).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}

export default function Transactions() {
  const { data: sales, isLoading } = useQuery({
    queryKey: ['sales'],
    queryFn: () => fetch('/api/sales?limit=100').then(r => r.json()),
    refetchInterval: 10000,
  })

  return (
    <div className="p-6">
      <h1 className="text-2xl font-bold text-gray-900 mb-6">Sales Transactions</h1>

      {isLoading && <div className="text-gray-500">Loading…</div>}

      <div className="space-y-3">
        {sales?.map((sale: any) => (
          <div key={sale.id} className="card">
            <div className="flex items-start justify-between mb-2">
              <div>
                <span className="font-semibold text-gray-900 text-sm">
                  {sale.customer_name ?? 'Walk-in'}
                </span>
                <span className="text-xs text-gray-500 ml-2">
                  #{sale.id} · {new Date(sale.created_at).toLocaleString('en-IN')}
                </span>
              </div>
              <div className="text-right">
                <div className="font-bold text-gray-900">{fmt(sale.total_paise)}</div>
                <div className="text-xs">
                  {sale.paid_paise > 0 && (
                    <span className="text-green-600">{fmt(sale.paid_paise)} cash</span>
                  )}
                  {sale.credit_paise > 0 && (
                    <span className="text-orange-500 ml-1">{fmt(sale.credit_paise)} udhaar</span>
                  )}
                </div>
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              {sale.items?.map((item: any, i: number) => (
                <span key={i} className="badge-gray text-xs">
                  {item.product_name} × {parseFloat(item.qty).toFixed(item.unit === 'piece' ? 0 : 1)} {item.unit}
                </span>
              ))}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
