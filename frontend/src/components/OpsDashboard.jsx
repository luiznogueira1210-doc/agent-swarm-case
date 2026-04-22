import { PieChart, Pie, Cell, Tooltip, Legend, ResponsiveContainer } from 'recharts'
import { useOpsData } from '../hooks/useOpsData'
import { StatsCard } from './StatsCard'
import { RecentInteractionsTable } from './RecentInteractionsTable'

const AGENT_COLORS = {
  knowledge: '#3B82F6',
  KNOWLEDGE: '#3B82F6',
  customer_support: '#8B5CF6',
  CUSTOMER_SUPPORT: '#8B5CF6',
  human_redirect: '#F97316',
  ESCALATION: '#F97316',
  custom: '#6B7280',
  CUSTOM: '#6B7280',
}

export function OpsDashboard() {
  const { data, loading } = useOpsData()

  if (loading) {
    return <div style={{ padding: 32, color: 'var(--color-text-muted)' }}>Loading…</div>
  }

  if (!data || data.total_interactions === 0) {
    return (
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', height: '100%', color: 'var(--color-text-muted)' }}>
        <div style={{ textAlign: 'center' }}>
          <div style={{ fontSize: 32, marginBottom: 12 }}>📊</div>
          <p>No interactions yet. Start a conversation to see data here.</p>
        </div>
      </div>
    )
  }

  const pieData = Object.entries(data.by_agent || {}).map(([name, value]) => ({ name, value }))

  return (
    <div style={{ padding: 24, overflowY: 'auto', height: '100%', display: 'flex', flexDirection: 'column', gap: 24 }}>
      {/* Stats row */}
      <div style={{ display: 'flex', gap: 16 }}>
        <StatsCard label="Total Interactions" value={data.total_interactions} />
        <StatsCard label="High Risk" value={data.high_risk_count} color="var(--color-risk-high)" />
        <StatsCard label="Escalations" value={data.human_escalations} color="#F97316" />
        <StatsCard label="Out of Scope" value={data.custom_refusals} color="var(--color-text-muted)" />
      </div>

      {/* Chart */}
      {pieData.length > 0 && (
        <div style={{ background: 'var(--color-surface)', border: '1px solid var(--color-border)', borderRadius: 'var(--radius)', padding: 24 }}>
          <h3 style={{ fontSize: 13, fontWeight: 600, marginBottom: 16, color: 'var(--color-text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
            By Agent
          </h3>
          <ResponsiveContainer width="100%" height={220}>
            <PieChart>
              <Pie data={pieData} dataKey="value" nameKey="name" cx="50%" cy="50%" outerRadius={80} label={({ name, value }) => `${name}: ${value}`}>
                {pieData.map(entry => (
                  <Cell key={entry.name} fill={AGENT_COLORS[entry.name] ?? '#6B7280'} />
                ))}
              </Pie>
              <Tooltip contentStyle={{ background: 'var(--color-surface-raised)', border: '1px solid var(--color-border)', borderRadius: 4 }} />
              <Legend />
            </PieChart>
          </ResponsiveContainer>
        </div>
      )}

      {/* Recent interactions */}
      <div style={{ background: 'var(--color-surface)', border: '1px solid var(--color-border)', borderRadius: 'var(--radius)', overflow: 'hidden' }}>
        <div style={{ padding: '16px 24px', borderBottom: '1px solid var(--color-border)' }}>
          <h3 style={{ fontSize: 13, fontWeight: 600, color: 'var(--color-text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
            Recent Interactions
          </h3>
        </div>
        <RecentInteractionsTable rows={data.recent_interactions ?? []} />
      </div>
    </div>
  )
}
