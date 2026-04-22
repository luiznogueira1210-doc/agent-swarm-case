import { useState } from 'react'
import {
  PieChart, Pie, Cell, Tooltip, Legend, ResponsiveContainer,
  BarChart, Bar, XAxis, YAxis, CartesianGrid,
} from 'recharts'
import { Brain } from 'lucide-react'
import { useOpsData } from '../hooks/useOpsData'
import { useOpsAnalysis } from '../hooks/useOpsAnalysis'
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

const RISK_COLORS = { HIGH: '#EF4444', MEDIUM: '#F59E0B', LOW: '#10B981' }

function SectionHeader({ title, children }) {
  return (
    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 16 }}>
      <h2 style={{ fontSize: 15, fontWeight: 700, color: 'var(--color-text)' }}>{title}</h2>
      {children}
    </div>
  )
}

function Panel({ children, style }) {
  return (
    <div style={{
      background: 'var(--color-surface)',
      border: '1px solid var(--color-border)',
      borderRadius: 'var(--radius)',
      overflow: 'hidden',
      ...style,
    }}>
      {children}
    </div>
  )
}

function PanelHeader({ title }) {
  return (
    <div style={{ padding: '14px 20px', borderBottom: '1px solid var(--color-border)' }}>
      <h3 style={{ fontSize: 12, fontWeight: 600, color: 'var(--color-text-muted)', textTransform: 'uppercase', letterSpacing: '0.07em' }}>
        {title}
      </h3>
    </div>
  )
}

function EmptyState({ message }) {
  return (
    <div style={{ padding: '24px 20px', color: 'var(--color-text-muted)', fontSize: 13, textAlign: 'center' }}>
      {message}
    </div>
  )
}

function secondsAgo(ts) {
  if (!ts) return null
  const diff = Math.floor((Date.now() - ts) / 1000)
  if (diff < 60) return `${diff}s ago`
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`
  return `${Math.floor(diff / 3600)}h ago`
}

function isWithinOneHour(timestamp) {
  if (!timestamp) return false
  const t = new Date(timestamp.replace(' ', 'T') + 'Z')
  return (Date.now() - t.getTime()) < 3_600_000
}

function formatTimestamp(ts) {
  if (!ts) return ''
  const d = new Date(ts.replace(' ', 'T') + 'Z')
  return d.toLocaleString([], { month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })
}

// Build BarChart data from risk_trend: [{day, risk_level, count}]
function buildTrendData(risk_trend) {
  const map = {}
  for (const { day, risk_level, count } of risk_trend) {
    if (!map[day]) map[day] = { day }
    map[day][risk_level] = count
  }
  return Object.values(map).sort((a, b) => a.day.localeCompare(b.day)).map(d => ({
    ...d,
    day: d.day.slice(5), // MM-DD
  }))
}

function UnresolvedEscalations({ rows }) {
  const [expanded, setExpanded] = useState(null)

  if (!rows?.length) {
    return (
      <Panel>
        <PanelHeader title="Unresolved Escalations" />
        <EmptyState message="No unresolved escalations — all clear" />
      </Panel>
    )
  }

  return (
    <Panel>
      <PanelHeader title="Unresolved Escalations" />
      <div>
        {rows.map((row, i) => {
          const hot = isWithinOneHour(row.timestamp)
          const open = expanded === i
          return (
            <div key={i}>
              <div
                onClick={() => setExpanded(open ? null : i)}
                style={{
                  display: 'flex',
                  alignItems: 'flex-start',
                  gap: 12,
                  padding: '12px 20px',
                  borderBottom: '1px solid var(--color-border)',
                  cursor: 'pointer',
                  background: open ? '#F9F9F9' : 'transparent',
                  transition: 'background 0.15s',
                }}
              >
                <div style={{
                  width: 8, height: 8, borderRadius: '50%', flexShrink: 0, marginTop: 5,
                  background: hot ? '#EF4444' : '#D1D5DB',
                  boxShadow: hot ? '0 0 0 3px #FEE2E2' : 'none',
                }} />
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ display: 'flex', gap: 10, alignItems: 'center', marginBottom: 2 }}>
                    <span style={{ fontFamily: 'monospace', fontSize: 12, fontWeight: 600, color: 'var(--color-text)' }}>
                      {row.user_id}
                    </span>
                    <span style={{ fontSize: 11, color: 'var(--color-text-muted)' }}>
                      {formatTimestamp(row.timestamp)}
                    </span>
                    {hot && (
                      <span style={{ fontSize: 10, fontWeight: 600, color: '#EF4444', background: '#FEE2E2', padding: '1px 6px', borderRadius: 4 }}>
                        &lt; 1h ago
                      </span>
                    )}
                  </div>
                  <div style={{ fontSize: 13, color: 'var(--color-text)', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: open ? 'normal' : 'nowrap' }}>
                    {row.summary}
                  </div>
                </div>
                <span style={{ fontSize: 11, color: 'var(--color-text-muted)', flexShrink: 0 }}>{open ? '▲' : '▼'}</span>
              </div>
              {open && (
                <div style={{ padding: '12px 20px 12px 40px', background: '#F5F5F5', borderBottom: '1px solid var(--color-border)', fontSize: 13 }}>
                  <div style={{ marginBottom: 6 }}>
                    <span style={{ color: 'var(--color-text-muted)', fontSize: 11, fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.05em' }}>Type </span>
                    <span style={{ color: 'var(--color-text)' }}>{row.interaction_type}</span>
                  </div>
                  <div>
                    <span style={{ color: 'var(--color-text-muted)', fontSize: 11, fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.05em' }}>Summary </span>
                    <span style={{ color: 'var(--color-text)' }}>{row.summary}</span>
                  </div>
                </div>
              )}
            </div>
          )
        })}
      </div>
    </Panel>
  )
}

function ScopeGaps({ rows }) {
  if (!rows?.length) {
    return (
      <Panel>
        <PanelHeader title="Scope Gaps" />
        <EmptyState message="No scope gaps detected" />
      </Panel>
    )
  }

  const maxCount = Math.max(...rows.map(r => r.count))

  return (
    <Panel>
      <div style={{ padding: '14px 20px', borderBottom: '1px solid var(--color-border)' }}>
        <h3 style={{ fontSize: 12, fontWeight: 600, color: 'var(--color-text-muted)', textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: 2 }}>
          Scope Gaps
        </h3>
        <p style={{ fontSize: 11, color: 'var(--color-text-muted)' }}>Users are asking about topics not in scope</p>
      </div>
      <div>
        {rows.map((row, i) => (
          <div key={i} style={{ padding: '10px 20px', borderBottom: '1px solid var(--color-border)', display: 'flex', alignItems: 'center', gap: 12 }}>
            <div style={{ flex: 1, fontSize: 13, color: 'var(--color-text)' }}>{row.summary}</div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexShrink: 0 }}>
              <div style={{ width: 80, height: 4, background: 'var(--color-border)', borderRadius: 2, overflow: 'hidden' }}>
                <div style={{ width: `${(row.count / maxCount) * 100}%`, height: '100%', background: '#6B7280', borderRadius: 2 }} />
              </div>
              <span style={{ fontSize: 12, fontWeight: 600, color: 'var(--color-text-muted)', minWidth: 20, textAlign: 'right' }}>
                {row.count}×
              </span>
            </div>
          </div>
        ))}
      </div>
    </Panel>
  )
}

function RiskTrend({ risk_trend }) {
  const trendData = buildTrendData(risk_trend ?? [])

  if (!trendData.length) {
    return (
      <Panel>
        <PanelHeader title="Risk Distribution — Last 7 Days" />
        <EmptyState message="No risk data available" />
      </Panel>
    )
  }

  return (
    <Panel>
      <PanelHeader title="Risk Distribution — Last 7 Days" />
      <div style={{ padding: '16px 20px 20px' }}>
        <ResponsiveContainer width="100%" height={200}>
          <BarChart data={trendData} margin={{ top: 0, right: 0, left: -20, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
            <XAxis dataKey="day" tick={{ fontSize: 11, fill: 'var(--color-text-muted)' }} />
            <YAxis tick={{ fontSize: 11, fill: 'var(--color-text-muted)' }} allowDecimals={false} />
            <Tooltip contentStyle={{ background: 'var(--color-surface)', border: '1px solid var(--color-border)', borderRadius: 4, fontSize: 12 }} />
            <Bar dataKey="HIGH" stackId="a" fill={RISK_COLORS.HIGH} name="High" />
            <Bar dataKey="MEDIUM" stackId="a" fill={RISK_COLORS.MEDIUM} name="Medium" />
            <Bar dataKey="LOW" stackId="a" fill={RISK_COLORS.LOW} name="Low" radius={[4, 4, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </Panel>
  )
}

const AREA_COLORS = {
  RAG: '#3B82F6',
  Router: '#8B5CF6',
  Guardrails: '#EF4444',
  Prompts: '#10B981',
}

function healthColor(score) {
  if (score >= 80) return '#00C566'
  if (score >= 50) return '#F59E0B'
  return '#EF4444'
}

function AgentBriefingPanel({ briefing, loading }) {
  if (loading) {
    return (
      <Panel>
        <div style={{ padding: '20px 24px', color: 'var(--color-text-muted)', fontSize: 13 }}>
          AI analysis running…
        </div>
      </Panel>
    )
  }
  if (!briefing) return null

  const { health_score, alerts, recommendations, patterns } = briefing

  return (
    <Panel>
      {/* Header */}
      <div style={{ padding: '14px 20px', borderBottom: '1px solid var(--color-border)', display: 'flex', alignItems: 'center', gap: 8 }}>
        <Brain size={14} style={{ color: '#8B5CF6' }} />
        <span style={{ fontSize: 12, fontWeight: 600, color: 'var(--color-text-muted)', textTransform: 'uppercase', letterSpacing: '0.07em' }}>
          AI Analysis
        </span>
        <span style={{ fontSize: 11, color: 'var(--color-text-muted)', marginLeft: 4 }}>agent-generated</span>
      </div>

      <div style={{ display: 'flex', gap: 0 }}>
        {/* Health Score */}
        <div style={{
          padding: '24px 28px',
          borderRight: '1px solid var(--color-border)',
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          minWidth: 120,
          flexShrink: 0,
        }}>
          <div style={{ fontSize: 48, fontWeight: 800, lineHeight: 1, color: healthColor(health_score) }}>
            {health_score}
          </div>
          <div style={{ fontSize: 11, fontWeight: 600, color: 'var(--color-text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em', marginTop: 6 }}>
            System Health
          </div>
          <div style={{ fontSize: 10, color: 'var(--color-text-muted)', marginTop: 2 }}>AI assessment</div>
        </div>

        {/* Alerts + Recommendations + Patterns */}
        <div style={{ flex: 1, display: 'flex', flexDirection: 'column' }}>

          {/* Alerts */}
          <div style={{ padding: '16px 20px', borderBottom: '1px solid var(--color-border)' }}>
            <div style={{ fontSize: 11, fontWeight: 600, color: 'var(--color-text-muted)', textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: 10 }}>
              Active Alerts
            </div>
            {alerts.length === 0 ? (
              <div style={{ fontSize: 13, color: '#10B981', display: 'flex', alignItems: 'center', gap: 6 }}>
                <span>✓</span> No active alerts
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                {alerts.map((alert, i) => (
                  <div key={i} style={{
                    paddingLeft: 10,
                    borderLeft: `3px solid ${alert.severity === 'HIGH' ? '#EF4444' : '#F59E0B'}`,
                    display: 'flex',
                    flexDirection: 'column',
                    gap: 2,
                  }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                      <span style={{
                        fontSize: 10, fontWeight: 700, padding: '1px 6px', borderRadius: 3,
                        background: alert.severity === 'HIGH' ? '#FEE2E2' : '#FEF3C7',
                        color: alert.severity === 'HIGH' ? '#EF4444' : '#D97706',
                      }}>
                        {alert.severity}
                      </span>
                      <span style={{ fontSize: 13, fontWeight: 500, color: 'var(--color-text)' }}>{alert.message}</span>
                    </div>
                    {alert.action && (
                      <div style={{ fontSize: 12, color: 'var(--color-text-muted)', paddingLeft: 2 }}>→ {alert.action}</div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Recommendations */}
          {recommendations.length > 0 && (
            <div style={{ padding: '16px 20px', borderBottom: '1px solid var(--color-border)' }}>
              <div style={{ fontSize: 11, fontWeight: 600, color: 'var(--color-text-muted)', textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: 10 }}>
                Recommendations
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                {recommendations.map((rec, i) => (
                  <div key={i} style={{ display: 'flex', gap: 10, alignItems: 'flex-start' }}>
                    <span style={{
                      fontSize: 10, fontWeight: 700, padding: '2px 7px', borderRadius: 3, flexShrink: 0,
                      background: (AREA_COLORS[rec.area] ?? '#6B7280') + '20',
                      color: AREA_COLORS[rec.area] ?? '#6B7280',
                      border: `1px solid ${(AREA_COLORS[rec.area] ?? '#6B7280')}40`,
                    }}>
                      {rec.area}
                    </span>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
                      <div style={{ fontSize: 13, color: 'var(--color-text)' }}>{rec.issue}</div>
                      <div style={{ fontSize: 12, color: 'var(--color-text-muted)' }}>Fix: {rec.fix}</div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Patterns */}
          {patterns.length > 0 && (
            <div style={{ padding: '16px 20px' }}>
              <div style={{ fontSize: 11, fontWeight: 600, color: 'var(--color-text-muted)', textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: 10 }}>
                Patterns Detected
              </div>
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                {patterns.map((p, i) => (
                  <div key={i} style={{ display: 'flex', gap: 10, alignItems: 'flex-start' }}>
                    <span style={{
                      fontSize: 10, fontWeight: 700, padding: '2px 6px', borderRadius: 3, flexShrink: 0, marginTop: 1,
                      background: p.risk === 'HIGH' ? '#FEE2E2' : p.risk === 'MEDIUM' ? '#FEF3C7' : '#D1FAE5',
                      color: p.risk === 'HIGH' ? '#EF4444' : p.risk === 'MEDIUM' ? '#D97706' : '#059669',
                    }}>
                      {p.risk}
                    </span>
                    <div>
                      <div style={{ fontSize: 13, color: 'var(--color-text)', fontWeight: 500 }}>{p.pattern}</div>
                      <div style={{ fontSize: 12, color: 'var(--color-text-muted)', marginTop: 1 }}>{p.evidence}</div>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </Panel>
  )
}

export function OpsDashboard() {
  const { data: insightsData, loading: insightsLoading } = useOpsData()
  const { data: analysis, briefing, loading: analysisLoading, briefingLoading, refresh, lastUpdated } = useOpsAnalysis()

  if (insightsLoading) {
    return <div style={{ padding: 32, color: 'var(--color-text-muted)' }}>Loading…</div>
  }

  if (!insightsData || insightsData.total_interactions === 0) {
    return (
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', height: '100%', color: 'var(--color-text-muted)' }}>
        <div style={{ textAlign: 'center' }}>
          <div style={{ fontSize: 32, marginBottom: 12 }}>📊</div>
          <p>No interactions yet. Start a conversation to see data here.</p>
        </div>
      </div>
    )
  }

  const pieData = Object.entries(insightsData.by_agent || {}).map(([name, value]) => ({ name, value }))

  return (
    <div style={{ padding: 24, overflowY: 'auto', height: '100%', display: 'flex', flexDirection: 'column', gap: 32 }}>

      {/* ── Overview ──────────────────────────────────────────── */}
      <section style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
        <SectionHeader title="Overview" />

        <div style={{ display: 'flex', gap: 16 }}>
          <StatsCard label="Total Interactions" value={insightsData.total_interactions} />
          <StatsCard label="High Risk" value={insightsData.high_risk_count} color="var(--color-risk-high)" />
          <StatsCard label="Escalations" value={insightsData.human_escalations} color="#F97316" />
          <StatsCard label="Out of Scope" value={insightsData.custom_refusals} color="var(--color-text-muted)" />
        </div>

        {pieData.length > 0 && (
          <Panel>
            <PanelHeader title="By Agent" />
            <ResponsiveContainer width="100%" height={220}>
              <PieChart>
                <Pie data={pieData} dataKey="value" nameKey="name" cx="50%" cy="50%" outerRadius={80}
                  label={({ name, value }) => `${name}: ${value}`}>
                  {pieData.map(entry => (
                    <Cell key={entry.name} fill={AGENT_COLORS[entry.name] ?? '#6B7280'} />
                  ))}
                </Pie>
                <Tooltip contentStyle={{ background: 'var(--color-surface)', border: '1px solid var(--color-border)', borderRadius: 4 }} />
                <Legend />
              </PieChart>
            </ResponsiveContainer>
          </Panel>
        )}

        <Panel style={{ overflow: 'hidden' }}>
          <PanelHeader title="Recent Interactions" />
          <RecentInteractionsTable rows={insightsData.recent_interactions ?? []} />
        </Panel>
      </section>

      {/* ── Intelligence Panel ────────────────────────────────── */}
      <section style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
        <SectionHeader title="Intelligence Panel">
          <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
            {lastUpdated && (
              <span style={{ fontSize: 11, color: 'var(--color-text-muted)' }}>
                Updated {secondsAgo(lastUpdated)}
              </span>
            )}
            <button
              onClick={refresh}
              disabled={analysisLoading}
              style={{
                padding: '6px 14px',
                borderRadius: 'var(--radius)',
                border: '1px solid var(--color-border)',
                background: 'var(--color-surface)',
                color: 'var(--color-text)',
                fontSize: 12,
                fontWeight: 600,
                cursor: analysisLoading ? 'not-allowed' : 'pointer',
                opacity: analysisLoading ? 0.6 : 1,
              }}
            >
              {analysisLoading ? 'Loading…' : 'Refresh'}
            </button>
          </div>
        </SectionHeader>

        {analysis ? (
          <>
            <AgentBriefingPanel briefing={briefing} loading={briefingLoading} />
            <UnresolvedEscalations rows={analysis.unresolved_escalations} />
            <ScopeGaps rows={analysis.scope_gaps} />
            <RiskTrend risk_trend={analysis.risk_trend} />
          </>
        ) : (
          <div style={{ color: 'var(--color-text-muted)', fontSize: 13, padding: 8 }}>
            {analysisLoading ? 'Loading intelligence panel…' : 'Failed to load analysis data.'}
          </div>
        )}
      </section>
    </div>
  )
}
