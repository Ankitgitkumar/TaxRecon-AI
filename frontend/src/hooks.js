import { useCallback, useEffect, useRef, useState } from 'react'

// Load data once (and on demand via reload). Keeps the previous data while reloading.
export function useAsync(loader, deps) {
  const [state, setState] = useState({ data: null, error: null, loading: true })
  const loaderRef = useRef(loader)
  loaderRef.current = loader

  const reload = useCallback(async () => {
    setState((s) => ({ ...s, loading: true }))
    try {
      const data = await loaderRef.current()
      setState({ data, error: null, loading: false })
      return data
    } catch (error) {
      setState((s) => ({ ...s, error, loading: false }))
      return null
    }
  }, [])

  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { reload() }, deps)
  return { ...state, reload }
}

// Call `tick` every `ms` while `active` is true.
export function useInterval(tick, ms, active) {
  const tickRef = useRef(tick)
  tickRef.current = tick
  useEffect(() => {
    if (!active) return undefined
    const id = setInterval(() => tickRef.current(), ms)
    return () => clearInterval(id)
  }, [ms, active])
}

// Browser tab title for each page.
export function useDocumentTitle(title) {
  useEffect(() => {
    document.title = title ? `${title} · GST Recon AI` : 'GST Recon AI'
  }, [title])
}
