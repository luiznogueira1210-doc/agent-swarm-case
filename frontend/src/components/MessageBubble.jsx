import ReactMarkdown from 'react-markdown'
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
        background: isUser ? 'var(--color-accent)' : 'var(--color-surface)',
        color: isUser ? 'var(--color-accent-dark)' : 'var(--color-text)',
        border: isUser ? 'none' : '1px solid var(--color-border)',
        fontSize: 14,
        lineHeight: 1.6,
        whiteSpace: isUser ? 'pre-wrap' : undefined,
        wordBreak: 'break-word',
      }}>
        {isUser
          ? message.content
          : <ReactMarkdown>{message.content.replace(/\\n/g, '\n')}</ReactMarkdown>
        }
      </div>
    </div>
  )
}
