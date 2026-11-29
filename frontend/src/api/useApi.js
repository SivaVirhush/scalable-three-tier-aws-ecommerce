import { useCallback, useEffect, useState } from 'react'
import { api, errorText } from './client'

export function useApi(path) {
  const [state, setState] = useState({ path: null, data: null, error: '', loading: true })
  const [revision, setRevision] = useState(0)
  const reload = useCallback(() => setRevision(value => value + 1), [])

  useEffect(() => {
    if (!path) return
    const controller = new AbortController()
    setState({ path, data: null, error: '', loading: true })
    api.get(path, { signal: controller.signal }).then(({ data }) => {
      if (!controller.signal.aborted) setState({ path, data, error: '', loading: false })
    }).catch(error => {
      if (!controller.signal.aborted) setState({ path, data: null, error: errorText(error), loading: false })
    })
    return () => controller.abort()
  }, [path, revision])

  if (state.path !== path || !path) return { data: null, error: '', loading: Boolean(path), reload }
  return { ...state, reload }
}

