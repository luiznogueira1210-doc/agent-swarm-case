const AGENT_MAP = {
  KNOWLEDGE: { label: 'Knowledge', color: '#3B82F6' },
  CUSTOMER_SUPPORT: { label: 'Support', color: '#8B5CF6' },
  ESCALATION: { label: 'Human', color: '#F97316' },
  CUSTOM: { label: 'Out of Scope', color: '#6B7280' },
  RISK: { label: 'Risk', color: '#EF4444' },
  knowledge: { label: 'Knowledge', color: '#3B82F6' },
  customer_support: { label: 'Support', color: '#8B5CF6' },
  human_redirect: { label: 'Human', color: '#F97316' },
  custom: { label: 'Out of Scope', color: '#6B7280' },
}

export function AgentBadge({ agent }) {
  if (!agent) return null
  const info = AGENT_MAP[agent] ?? { label: agent, color: '#6B7280' }
  return (
    <span style={{
      display: 'inline-block',
      padding: '2px 8px',
      borderRadius: 4,
      fontSize: 11,
      fontWeight: 500,
      background: info.color + '18',
      color: info.color,
      border: `1px solid ${info.color}55`,
    }}>
      {info.label}
    </span>
  )
}
