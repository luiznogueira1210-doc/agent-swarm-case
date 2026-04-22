import ReactMarkdown from 'react-markdown'

export function MessageBubble({ message }) {
  const isUser = message.role === 'user'

  return (
    <div style={{
      display: 'flex',
      flexDirection: 'column',
      alignItems: isUser ? 'flex-end' : 'flex-start',
      marginBottom: 16,
    }}>
      {!isUser && (
        <div style={{ fontSize: 11, fontWeight: 600, color: 'var(--color-primary)', marginBottom: 4 }}>
          Buzz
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
