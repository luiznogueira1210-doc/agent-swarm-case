import { useAuth } from '../hooks/useAuth'

export function LoginGate({ children }) {
  const { loading, authenticated, email } = useAuth()

  if (loading) {
    return (
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', height: '100vh', color: 'var(--color-text-muted)' }}>
        Loading…
      </div>
    )
  }

  if (!authenticated) {
    return (
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', height: '100vh' }}>
        <div style={{
          background: 'var(--color-surface)',
          border: '1px solid var(--color-border)',
          borderRadius: 12,
          padding: '48px 40px',
          textAlign: 'center',
          width: 340,
        }}>
          <div style={{ fontSize: 32, fontWeight: 700, color: 'var(--color-primary)', marginBottom: 8 }}>
            AgentSwarm
          </div>
          <p style={{ color: 'var(--color-text-muted)', marginBottom: 32, fontSize: 14 }}>
            Multi-agent AI customer support
          </p>
          <a
            href="/auth/google"
            style={{
              display: 'block',
              padding: '12px 24px',
              background: 'var(--color-primary)',
              color: '#000',
              borderRadius: 'var(--radius)',
              textDecoration: 'none',
              fontWeight: 600,
              fontSize: 14,
            }}
          >
            Sign in with Google
          </a>
        </div>
      </div>
    )
  }

  return (
    <>
      <div style={{
        display: 'flex',
        justifyContent: 'flex-end',
        alignItems: 'center',
        gap: 12,
        padding: '8px 24px',
        borderBottom: '1px solid var(--color-border)',
        background: 'var(--color-surface)',
        fontSize: 13,
      }}>
        <span style={{ color: 'var(--color-text-muted)' }}>{email}</span>
        <a href="/auth/logout" style={{ color: 'var(--color-text-muted)', textDecoration: 'none', fontSize: 12 }}>
          Logout
        </a>
      </div>
      {children}
    </>
  )
}
