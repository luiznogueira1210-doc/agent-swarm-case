export function StatsCard({ label, value, color }) {
  return (
    <div style={{
      background: 'var(--color-surface)',
      border: '1px solid var(--color-border)',
      borderRadius: 'var(--radius)',
      padding: '20px 24px',
      flex: 1,
    }}>
      <div style={{ color: 'var(--color-text-muted)', fontSize: 'clamp(11px, 0.85vw, 13px)', fontWeight: 500, marginBottom: 8, textTransform: 'uppercase', letterSpacing: '0.05em' }}>
        {label}
      </div>
      <div style={{ fontSize: 'clamp(24px, 2vw, 36px)', fontWeight: 700, color: color ?? 'var(--color-text)' }}>
        {value ?? 0}
      </div>
    </div>
  )
}
