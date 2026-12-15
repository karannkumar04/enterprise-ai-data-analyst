import { useCallback, useEffect, useState } from 'react'
import { message } from './state'

/** Load data for the current inputs, ignoring answers that arrive after the inputs changed. */
export function useLoad<T>(load: (() => Promise<T>) | null, key: string) {
  const [state, setState] = useState<{ data: T | null; error: string | null; loading: boolean }>({ data: null, error: null, loading: true })
  const [round, setRound] = useState(0)
  useEffect(() => {
    if (!load) return
    let live = true
    setState((s) => ({ ...s, loading: true, error: null }))
    load().then((data) => live && setState({ data, error: null, loading: false })).catch((e) => live && setState({ data: null, error: message(e), loading: false }))
    return () => { live = false }
    // `key` describes everything `load` depends on.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, round])
  const reload = useCallback(() => setRound((r) => r + 1), [])
  return { ...state, reload }
}
