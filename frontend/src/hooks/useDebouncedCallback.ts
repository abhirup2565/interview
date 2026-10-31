import { useEffect, useLayoutEffect, useMemo, useRef } from 'react'

export interface DebouncedCallback<TArgs extends unknown[]> {
  /** Schedule a call; a newer call within `delay` replaces it. */
  run: (...args: TArgs) => void
  /** Call now with the pending arguments, if any. */
  flush: () => void
  /** Drop the pending call. */
  cancel: () => void
}

/**
 * Debounce a callback. The latest `callback` is always used, and a pending
 * call is dropped when the component unmounts. `delay <= 0` calls immediately.
 */
export function useDebouncedCallback<TArgs extends unknown[]>(
  callback: (...args: TArgs) => void,
  delay: number,
): DebouncedCallback<TArgs> {
  const callbackRef = useRef(callback)
  const timerRef = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  const pendingRef = useRef<TArgs | null>(null)

  useLayoutEffect(() => {
    callbackRef.current = callback
  })

  useEffect(() => () => clearTimeout(timerRef.current), [])

  return useMemo(() => {
    const flush = () => {
      clearTimeout(timerRef.current)
      const args = pendingRef.current
      pendingRef.current = null
      if (args) callbackRef.current(...args)
    }
    return {
      run: (...args: TArgs) => {
        pendingRef.current = args
        clearTimeout(timerRef.current)
        if (delay <= 0) flush()
        else timerRef.current = setTimeout(flush, delay)
      },
      flush,
      cancel: () => {
        clearTimeout(timerRef.current)
        pendingRef.current = null
      },
    }
  }, [delay])
}
