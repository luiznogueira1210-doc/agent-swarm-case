import { AgentBadge } from './AgentBadge'
import { RiskBadge } from './RiskBadge'

function formatTime(ts) {
  if (!ts) return ''
  try {
    return new Date(ts).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  } catch {
    return ts
  }
}

const TH = { padding: '8px 12px', color: 'var(--color-text-muted)', fontSize: 11, textTransform: 'uppercase', letterSpacing: '0.05em', fontWeight: 500, textAlign: 'left', borderBottom: '1px solid var(--color-border)', whiteSpace: 'nowrap' }
const TD = { padding: '10px 12px', borderBottom: '1px solid var(--color-border)', fontSize: 13, verticalAlign: 'middle' }

export function RecentInteractionsTable({ rows = [] }) {
  return (
    <div style={{ overflowX: 'auto' }}>
      <table style={{ width: '100%', borderCollapse: 'collapse' }}>
        <thead>
          <tr>
            <th style={TH}>Time</th>
            <th style={TH}>Agent</th>
            <th style={TH}>Type</th>
            <th style={TH}>Risk</th>
            <th style={{ ...TH, width: '100%' }}>Summary</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(r => (
            <tr key={r.id} style={{ transition: 'background 0.1s' }}>
              <td style={{ ...TD, fontFamily: 'monospace', fontSize: 12, color: 'var(--color-text-muted)' }}>{formatTime(r.timestamp)}</td>
              <td style={TD}><AgentBadge agent={r.agent_used} /></td>
              <td style={{ ...TD, color: 'var(--color-text-muted)', fontFamily: 'monospace', fontSize: 12 }}>{r.interaction_type ?? '—'}</td>
              <td style={TD}><RiskBadge level={r.risk_level} /></td>
              <td style={{ ...TD, color: 'var(--color-text-muted)', minWidth: 200, whiteSpace: 'normal', wordBreak: 'break-word' }}>{r.summary ?? ''}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
