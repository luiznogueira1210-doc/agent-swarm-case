const JSON_HEADERS = { 'Content-Type': 'application/json' }

async function request(path, options = {}) {
  const res = await fetch(path, { headers: JSON_HEADERS, ...options })
  if (res.status === 401) {
    window.location.href = '/auth/google'
    return null
  }
  return res
}

export async function getAuthStatus() {
  try {
    const res = await fetch('/auth/me')
    if (res.status === 401) return { authenticated: false }
    return res.json()
  } catch {
    return { authenticated: false }
  }
}

export async function sendMessage(message, userId, history = []) {
  const res = await request('/chat', {
    method: 'POST',
    body: JSON.stringify({ message, user_id: userId, history }),
  })
  if (!res) return null
  return res.json()
}

export async function getUsers() {
  try {
    const res = await request('/users')
    if (!res || !res.ok) return []
    return res.json()
  } catch {
    return []
  }
}

export async function getInsights() {
  const res = await request('/ops/insights')
  if (!res) return null
  return res.json()
}

export async function getAnalysis() {
  const res = await request('/ops/analysis')
  if (!res) return null
  return res.json()
}

export async function getBriefing() {
  const res = await request('/ops/briefing')
  if (!res) return null
  return res.json()
}
