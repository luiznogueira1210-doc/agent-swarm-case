import { useState } from 'react'
import { sendMessage } from '../api/client'

export function useChat() {
  const [messages, setMessages] = useState([])
  const [loading, setLoading] = useState(false)
  const [userId, setUserId] = useState('user_001')

  function changeUser(newUserId) {
    setUserId(newUserId)
    setMessages([])
  }

  async function submit(text) {
    if (!text.trim() || loading) return

    const userMsg = { id: Date.now(), role: 'user', content: text }
    setMessages(prev => [...prev, userMsg])
    setLoading(true)

    try {
      const data = await sendMessage(text, userId)
      if (data) {
        setMessages(prev => [...prev, {
          id: Date.now() + 1,
          role: 'assistant',
          content: data.response,
          agent: data.agent_used,
          riskLevel: data.metadata?.risk_level ?? null,
        }])
      }
    } catch (err) {
      setMessages(prev => [...prev, {
        id: Date.now() + 1,
        role: 'assistant',
        content: 'Something went wrong. Please try again.',
        agent: null,
        riskLevel: null,
      }])
    } finally {
      setLoading(false)
    }
  }

  return { messages, loading, userId, setUserId: changeUser, submit }
}
