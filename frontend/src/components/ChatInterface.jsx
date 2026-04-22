import { useEffect, useRef, useState } from 'react'
import { useChat } from '../hooks/useChat'
import { MessageBubble } from './MessageBubble'
import { getUsers } from '../api/client'

export function ChatInterface() {
  const { messages, loading, userId, setUserId, submit } = useChat()
  const [input, setInput] = useState('')
  const [users, setUsers] = useState([])
  const bottomRef = useRef(null)
  const textareaRef = useRef(null)

  useEffect(() => {
    getUsers().then(list => {
      setUsers(list)
      if (list.length > 0 && !list.find(u => u.user_id === userId)) {
        setUserId(list[0].user_id)
      }
    })
  }, [])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, loading])

  function handleKeyDown(e) {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSend()
    }
  }

  function handleSend() {
    const text = input.trim()
    if (!text) return
    setInput('')
    if (textareaRef.current) textareaRef.current.style.height = ''
    submit(text)
  }

  function handleInput(e) {
    setInput(e.target.value)
    e.target.style.height = ''
    e.target.style.height = Math.min(e.target.scrollHeight, 120) + 'px'
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%' }}>
      {/* Messages */}
      <div style={{ flex: 1, overflowY: 'auto', padding: '20px 24px' }}>
        {messages.length === 0 && (
          <div style={{ textAlign: 'center', color: 'var(--color-text-muted)', marginTop: 80 }}>
            <div style={{ fontSize: 32, marginBottom: 12 }}>💬</div>
            <p>Start a conversation</p>
          </div>
        )}
        {messages.map(msg => <MessageBubble key={msg.id} message={msg} />)}
        {loading && (
          <div style={{ color: 'var(--color-text-muted)', fontSize: 13, marginBottom: 16 }}>
            <TypingDots />
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      {/* Input bar */}
      <div style={{
        display: 'flex',
        gap: 8,
        alignItems: 'flex-end',
        padding: '12px 24px',
        borderTop: '1px solid var(--color-border)',
        background: 'var(--color-surface)',
      }}>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 3, flexShrink: 0 }}>
          <label style={{ fontSize: 10, fontWeight: 600, color: 'var(--color-text-muted)', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
            User
          </label>
          <select
            value={userId}
            onChange={e => setUserId(e.target.value)}
            style={{
              width: 170,
              padding: '9px 10px',
              borderRadius: 'var(--radius)',
              border: '1px solid var(--color-primary)',
              background: 'var(--color-surface)',
              color: 'var(--color-text)',
              fontFamily: 'monospace',
              fontSize: 12,
              outline: 'none',
              cursor: 'pointer',
            }}
          >
            {users.map(u => (
              <option key={u.user_id} value={u.user_id}>
                {u.user_id} — {u.name}
              </option>
            ))}
          </select>
        </div>
        <textarea
          ref={textareaRef}
          value={input}
          onChange={handleInput}
          onKeyDown={handleKeyDown}
          placeholder="Type a message…"
          rows={1}
          disabled={loading}
          style={{
            flex: 1,
            padding: '9px 14px',
            borderRadius: 'var(--radius)',
            border: '1px solid var(--color-border)',
            background: 'var(--color-bg)',
            color: 'var(--color-text)',
            resize: 'none',
            lineHeight: 1.5,
            fontSize: 'clamp(14px, 1.1vw, 16px)',
            fontFamily: 'var(--font)',
            maxHeight: 120,
            outline: 'none',
          }}
        />
        <button
          onClick={handleSend}
          disabled={loading || !input.trim()}
          style={{
            padding: '9px 18px',
            borderRadius: 'var(--radius)',
            border: 'none',
            background: 'var(--color-primary)',
            color: '#000',
            fontWeight: 600,
            fontSize: 14,
            cursor: loading ? 'not-allowed' : 'pointer',
            flexShrink: 0,
            opacity: loading || !input.trim() ? 0.5 : 1,
          }}
        >
          Send
        </button>
      </div>
    </div>
  )
}

function TypingDots() {
  return (
    <span style={{ display: 'inline-flex', gap: 4, alignItems: 'center' }}>
      {[0, 1, 2].map(i => (
        <span key={i} style={{
          width: 6, height: 6, borderRadius: '50%',
          background: 'var(--color-text-muted)',
          animation: `bounce 1s infinite ${i * 0.15}s`,
        }} />
      ))}
      <style>{`@keyframes bounce{0%,80%,100%{transform:translateY(0)}40%{transform:translateY(-4px)}}`}</style>
    </span>
  )
}
