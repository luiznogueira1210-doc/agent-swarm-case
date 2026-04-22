const RISK_MAP = {
  HIGH: { color: '#EF4444' },
  MEDIUM: { color: '#F59E0B' },
  LOW: { color: '#10B981' },
}

export function RiskBadge({ level }) {
  if (!level || !RISK_MAP[level]) return null
  const { color } = RISK_MAP[level]
  return (
    <span style={{
      display: 'inline-block',
      padding: '2px 8px',
      borderRadius: 12,
      fontSize: 11,
      fontWeight: 600,
      background: color + '22',
      color,
      border: `1px solid ${color}44`,
    }}>
      {level}
    </span>
  )
}
