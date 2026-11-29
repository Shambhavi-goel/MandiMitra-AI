import { useQuery } from '@tanstack/react-query'
import { AlertTriangle } from 'lucide-react'

function fmt(paise: number) {
  return `₹${(paise / 100).toLocaleString('en-IN', { maximumFractionDigits: 2 })}`
}

export default function Inventory() {
  const { data: products, isLoading } = useQuery({
    queryKey: ['products'],
    queryFn: () => fetch('/api/products').then(r => r.json()),
    refetchInterval: 10000,
  })

  return (
    <div className="p-6">
      <h1 className="text-2xl font-bold text-gray-900 mb-6">Inventory</h1>

      {isLoading && <div className="text-gray-500">Loading…</div>}

      <div className="card overflow-hidden p-0">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 border-b">
            <tr>
              <th className="text-left px-4 py-3 font-semibold text-gray-700">Product</th>
              <th className="text-right px-4 py-3 font-semibold text-gray-700">Stock</th>
              <th className="text-right px-4 py-3 font-semibold text-gray-700">Threshold</th>
              <th className="text-right px-4 py-3 font-semibold text-gray-700">Price</th>
              <th className="text-right px-4 py-3 font-semibold text-gray-700">Sold 7d</th>
              <th className="px-4 py-3 font-semibold text-gray-700">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {products?.map((p: any) => (
              <tr
                key={p.id}
                className={p.low_stock ? 'bg-red-50' : 'hover:bg-gray-50'}
              >
                <td className="px-4 py-2.5">
                  <div className="font-medium text-gray-900">{p.name}</div>
                  {p.aliases?.length > 0 && (
                    <div className="text-xs text-gray-400">{p.aliases.slice(0, 3).join(', ')}</div>
                  )}
                </td>
                <td className="px-4 py-2.5 text-right font-mono">
                  {parseFloat(p.stock_qty).toFixed(p.unit === 'piece' ? 0 : 1)} {p.unit}
                </td>
                <td className="px-4 py-2.5 text-right text-gray-500 font-mono">
                  {parseFloat(p.reorder_threshold).toFixed(p.unit === 'piece' ? 0 : 1)}
                </td>
                <td className="px-4 py-2.5 text-right">{fmt(p.price_paise)}</td>
                <td className="px-4 py-2.5 text-right text-gray-600 font-mono">
                  {parseFloat(p.sold_7d ?? 0).toFixed(1)}
                </td>
                <td className="px-4 py-2.5">
                  {p.low_stock ? (
                    <span className="badge-red flex items-center gap-1 w-fit">
                      <AlertTriangle className="w-3 h-3" /> Low
                    </span>
                  ) : (
                    <span className="badge-green">OK</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
