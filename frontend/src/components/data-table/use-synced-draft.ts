import { useState } from 'react'

/**
 * Local "draft" state for an input whose committed value lives elsewhere
 * (table state, possibly debounced). The draft follows the committed value
 * when that changes from outside (e.g. "Clear all"), but not when the change
 * is just the draft being committed.
 */
export function useSyncedDraft<T>(committed: T, isSame: (a: T, b: T) => boolean): [T, (value: T) => void] {
  const [draft, setDraft] = useState(committed)
  const [lastCommitted, setLastCommitted] = useState(committed)

  if (!isSame(committed, lastCommitted)) {
    setLastCommitted(committed)
    if (!isSame(committed, draft)) setDraft(committed)
  }

  return [draft, setDraft]
}
