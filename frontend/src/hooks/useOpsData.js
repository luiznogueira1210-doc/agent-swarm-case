import { useEffect, useState } from 'react'
import { getInsights } from '../api/client'

export function useOpsData() {
  const [data, setData] = useState(null)
  const [loading, setLoading] = useState(true)

  async function refresh() {
    try {
      const d = await getInsights()
      if (d) setData(d)
    } catch {
      // non-fatal
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    refresh()
    const id = setInterval(refresh, 30_000)
    return () => clearInterval(id)
  }, [])

  return { data, loading }
}
