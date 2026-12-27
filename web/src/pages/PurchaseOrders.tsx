import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'

function fmt(paise: number) {
  return `₹${(paise / 100).toLocaleString('en-IN', { maximumFractionDigits: 0 })}`
}

const STATUS_COLORS: Record<string, string> = {
  draft: 'badge-yellow',
  approved: 'badge-green',
  placed: 'badge-blue',
  cancelled: 'badge-gray',
}

export default function PurchaseOrders() {
  const queryClient = useQueryClient()

  const { data: pos, isLoading } = useQuery({
    queryKey: ['purchase-orders'],
    queryFn: () => fetch('/api/purchase-orders').then(r => r.json()),
    refetchInterval: 15000,
  })

  const approveMutation = useMutation({
    mutationFn: async (poId: number) => {
      const response = await fetch(`/api/purchase-orders/${poId}/approve`, { method: 'POST' })
      const result = await response.json()
      if (!response.ok) throw new Error(result.detail ?? 'Approval failed')
      return result
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['purchase-orders'] }),
  })

  return (
    <div className="p-6">
      <h1 className="text-2xl font-bold text-gray-900 mb-6">Purchase Orders</h1>

      {isLoading && <div className="text-gray-500">Loading…</div>}

      {approveMutation.isError && <p role="alert" className="text-red-700 mb-3">{approveMutation.error.message}</p>}
      <div className="space-y-3">
        {pos?.map((po: any) => (
          <div key={po.id} className="card">
            <div className="flex items-start justify-between mb-2">
              <div>
                <span className="font-semibold text-sm">PO #{po.id}</span>
                <span className={`ml-2 ${STATUS_COLORS[po.status] ?? 'badge-gray'}`}>{po.status}</span>
                <div className="text-xs text-gray-500 mt-0.5">
                  {po.supplier_name} · {new Date(po.created_at).toLocaleDateString('en-IN')}
                </div>
              </div>
              <div className="text-right">
                <div className="font-bold">{fmt(po.total_paise)}</div>
                {po.status === 'draft' && (
                  <button
                    disabled={approveMutation.isPending}
                    onClick={() => { if (window.confirm(`Approve PO #${po.id} for ${fmt(po.total_paise)}? This records approval locally, not a supplier order.`)) approveMutation.mutate(po.id) }}
                    className="mt-1 text-xs bg-green-500 hover:bg-green-600 text-white px-3 py-1 rounded-lg"
                  >
                    Approve
                  </button>
                )}
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              {po.items?.map((item: any, i: number) => (
                <span key={i} className="badge-gray text-xs">
                  {item.product_name} × {parseFloat(item.qty).toFixed(1)} {item.unit}
                </span>
              ))}
            </div>
          </div>
        ))}
        {pos?.length === 0 && (
          <div className="card text-sm text-gray-400 text-center py-8">
            No purchase orders yet. Ask MandiMitra to suggest a reorder.
          </div>
        )}
      </div>
    </div>
  )
}
