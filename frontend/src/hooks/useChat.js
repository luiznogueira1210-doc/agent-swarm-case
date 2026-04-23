import { useRef, useState } from 'react'
import { sendMessage } from '../api/client'

export function useChat() {
  const [messages, setMessages] = useState([])
  const [loading, setLoading] = useState(false)
  const [userId, setUserId] = useState('user_001')
  const historyRef = useRef([])

  function changeUser(newUserId) {
    setUserId(newUserId)
    setMessages([])
    historyRef.current = []
  }

  async function submit(text) {
    if (!text.trim() || loading) return

    const userMsg = { id: Date.now(), role: 'user', content: text }
    setMessages(prev => [...prev, userMsg])
    historyRef.current.push({ role: 'user', content: text })
    setLoading(true)

    try {
      const history = historyRef.current.slice(-6)
      const data = await sendMessage(text, userId, history)
      if (data) {
        const responseText = data.response
        historyRef.current.push({ role: 'assistant', content: responseText })
        setMessages(prev => [...prev, {
          id: Date.now() + 1,
          role: 'assistant',
          content: responseText,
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
