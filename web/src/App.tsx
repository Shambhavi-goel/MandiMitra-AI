import { BrowserRouter, Routes, Route, NavLink } from 'react-router-dom'
import { useState } from 'react'
import {
  Mic, Package, Users, ShoppingCart, ClipboardList, BarChart2, FileText, Home
} from 'lucide-react'
import Dashboard from './pages/Dashboard'
import Inventory from './pages/Inventory'
import LedgerPage from './pages/LedgerPage'
import Transactions from './pages/Transactions'
import ActionLog from './pages/ActionLog'
import PurchaseOrders from './pages/PurchaseOrders'
import { VoiceProvider } from './hooks/useVoice'

const navItems = [
  { to: '/', label: 'Dashboard', icon: Home },
  { to: '/inventory', label: 'Inventory', icon: Package },
  { to: '/ledger', label: 'Ledger', icon: Users },
  { to: '/transactions', label: 'Sales', icon: ShoppingCart },
  { to: '/purchase-orders', label: 'Orders', icon: FileText },
  { to: '/actions', label: 'Action Log', icon: ClipboardList },
]

export default function App() {
  return (
    <BrowserRouter>
      <VoiceProvider>
        <div className="min-h-screen flex">
          {/* Sidebar */}
          <aside className="w-56 bg-white border-r border-gray-200 flex flex-col">
            <div className="px-4 py-5 border-b border-gray-100">
              <div className="flex items-center gap-2">
                <div className="w-8 h-8 bg-brand-500 rounded-lg flex items-center justify-center">
                  <Mic className="w-4 h-4 text-white" />
                </div>
                <div>
                  <div className="font-bold text-gray-900 text-sm">MandiMitra</div>
                  <div className="text-xs text-gray-500">AI Shop Assistant</div>
                </div>
              </div>
            </div>
            <nav className="flex-1 py-4 px-2 space-y-1">
              {navItems.map(({ to, label, icon: Icon }) => (
                <NavLink
                  key={to}
                  to={to}
                  end={to === '/'}
                  className={({ isActive }) =>
                    `flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-colors ${
                      isActive
                        ? 'bg-brand-50 text-brand-700'
                        : 'text-gray-600 hover:bg-gray-100'
                    }`
                  }
                >
                  <Icon className="w-4 h-4" />
                  {label}
                </NavLink>
              ))}
            </nav>
          </aside>

          {/* Main content */}
          <main className="flex-1 overflow-auto">
            <Routes>
              <Route path="/" element={<Dashboard />} />
              <Route path="/inventory" element={<Inventory />} />
              <Route path="/ledger" element={<LedgerPage />} />
              <Route path="/transactions" element={<Transactions />} />
              <Route path="/purchase-orders" element={<PurchaseOrders />} />
              <Route path="/actions" element={<ActionLog />} />
            </Routes>
          </main>
        </div>
      </VoiceProvider>
    </BrowserRouter>
  )
}
