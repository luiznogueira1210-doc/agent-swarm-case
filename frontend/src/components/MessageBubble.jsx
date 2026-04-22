import { AgentBadge } from './AgentBadge'

export function MessageBubble({ message }) {
  const isUser = message.role === 'user'

  return (
    <div style={{
      display: 'flex',
      flexDirection: 'column',
      alignItems: isUser ? 'flex-end' : 'flex-start',
      marginBottom: 16,
    }}>
      {!isUser && message.agent && (
        <div style={{ display: 'flex', gap: 6, marginBottom: 4 }}>
          <AgentBadge agent={message.agent} />
        </div>
      )}
      <div style={{
        maxWidth: '70%',
        padding: '10px 14px',
        borderRadius: isUser ? '16px 16px 4px 16px' : '16px 16px 16px 4px',
        background: isUser ? 'var(--color-primary)' : 'var(--color-surface-raised)',
        color: isUser ? '#000' : 'var(--color-text)',
        fontSize: 14,
        lineHeight: 1.6,
        whiteSpace: 'pre-wrap',
        wordBreak: 'break-word',
      }}>
        {message.content}
      </div>
    </div>
  )
}
