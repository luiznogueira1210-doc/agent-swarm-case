import { useState } from 'react'
import { Lock, X } from 'lucide-react'
import { LoginGate } from './components/LoginGate'
import { ChatInterface } from './components/ChatInterface'
import { OpsDashboard } from './components/OpsDashboard'

export function App() {
  const [sidebarOpen, setSidebarOpen] = useState(false)

  return (
    <LoginGate>
      <div style={{ display: 'flex', flexDirection: 'column', height: '100%', position: 'relative' }}>
        {/* Top bar */}
        <div style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          padding: '0 24px',
          height: 48,
          borderBottom: '1px solid var(--color-border)',
          background: 'var(--color-surface)',
          flexShrink: 0,
        }}>
          <span style={{ fontWeight: 600, fontSize: 15 }}>InfinitePay Assistant</span>
          <button
            onClick={() => setSidebarOpen(o => !o)}
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 6,
              padding: '6px 14px',
              borderRadius: 'var(--radius)',
              border: '1px solid var(--color-border)',
              background: sidebarOpen ? 'var(--color-surface-raised)' : 'var(--color-bg)',
              color: 'var(--color-text)',
              fontSize: 13,
              fontWeight: 500,
              cursor: 'pointer',
            }}
          >
            <Lock size={13} />
            Admin
          </button>
        </div>

        {/* Main area */}
        <div style={{ flex: 1, overflow: 'hidden', position: 'relative' }}>
          <div style={{ height: '100%', display: 'flex', flexDirection: 'column' }}>
            <ChatInterface />
          </div>

          {/* Full-screen overlay panel */}
          {sidebarOpen && (
            <>
              {/* Backdrop */}
              <div
                onClick={() => setSidebarOpen(false)}
                style={{
                  position: 'fixed',
                  inset: 0,
                  background: 'rgba(0,0,0,0.7)',
                  zIndex: 200,
                }}
              />
              {/* Panel */}
              <div style={{
                position: 'fixed',
                top: '50%',
                left: '50%',
                transform: 'translate(-50%, -50%)',
                width: '90vw',
                height: '90vh',
                background: 'var(--color-surface)',
                border: '1px solid var(--color-border)',
                borderRadius: 'var(--radius)',
                display: 'flex',
                flexDirection: 'column',
                boxShadow: '0 24px 80px rgba(0,0,0,0.6)',
                zIndex: 201,
              }}>
                <div style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  padding: '14px 24px',
                  borderBottom: '1px solid var(--color-border)',
                  flexShrink: 0,
                }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                    <Lock size={14} style={{ color: 'var(--color-text-muted)' }} />
                    <span style={{ fontWeight: 600, fontSize: 15 }}>Operations Dashboard</span>
                    <span style={{
                      fontSize: 10,
                      fontWeight: 600,
                      letterSpacing: '0.05em',
                      color: 'var(--color-text-muted)',
                      background: 'var(--color-surface-raised)',
                      padding: '2px 6px',
                      borderRadius: 4,
                    }}>ADMIN ONLY</span>
                  </div>
                  <button
                    onClick={() => setSidebarOpen(false)}
                    style={{
                      background: 'none',
                      border: '1px solid var(--color-border)',
                      borderRadius: 'var(--radius-sm)',
                      cursor: 'pointer',
                      color: 'var(--color-text-muted)',
                      display: 'flex',
                      alignItems: 'center',
                      padding: 6,
                    }}
                  >
                    <X size={16} />
                  </button>
                </div>
                <div style={{ flex: 1, overflowY: 'auto' }}>
                  <OpsDashboard />
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </LoginGate>
  )
}
