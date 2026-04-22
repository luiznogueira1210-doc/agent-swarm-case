import { useEffect, useState } from 'react'
import { getAuthStatus } from '../api/client'

export function useAuth() {
  const [state, setState] = useState({ loading: true, authenticated: false, email: null })

  useEffect(() => {
    getAuthStatus().then(data => {
      setState({ loading: false, authenticated: !!data?.authenticated, email: data?.email ?? null })
    })
  }, [])

  return state
}
