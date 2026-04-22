import { useCallback, useEffect, useRef, useState } from 'react'
import { getAnalysis, getBriefing } from '../api/client'

export function useOpsAnalysis() {
  const [data, setData] = useState(null)
  const [briefing, setBriefing] = useState(null)
  const [loading, setLoading] = useState(true)
  const [briefingLoading, setBriefingLoading] = useState(true)
  const [error, setError] = useState(null)
  const [lastUpdated, setLastUpdated] = useState(null)
  const analysisTimer = useRef(null)
  const briefingTimer = useRef(null)

  const refresh = useCallback(async () => {
    try {
      const d = await getAnalysis()
      if (d) {
        setData(d)
        setLastUpdated(Date.now())
        setError(null)
      }
    } catch (err) {
      setError(err)
    } finally {
      setLoading(false)
    }
  }, [])

  const refreshBriefing = useCallback(async () => {
    try {
      const b = await getBriefing()
      if (b) setBriefing(b)
    } catch {
      // non-fatal
    } finally {
      setBriefingLoading(false)
    }
  }, [])

  useEffect(() => {
    refresh()
    analysisTimer.current = setInterval(refresh, 60_000)
    return () => clearInterval(analysisTimer.current)
  }, [refresh])

  useEffect(() => {
    refreshBriefing()
    briefingTimer.current = setInterval(refreshBriefing, 300_000)
    return () => clearInterval(briefingTimer.current)
  }, [refreshBriefing])

  return { data, briefing, loading, briefingLoading, error, refresh, refreshBriefing, lastUpdated }
}
