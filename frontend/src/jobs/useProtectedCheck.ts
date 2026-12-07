import { useEffect, useState } from 'react'

import { apiFetch } from '../api'
import { toPayload, type CriterionDraft, type Warning } from './types'

/** Ask the server which criteria refer to protected attributes (debounced; advisory only). */
export function useProtectedCheck(items: CriterionDraft[]): Warning[] {
  const [warnings, setWarnings] = useState<Warning[]>([])
  const signature = JSON.stringify(items.map((c) => [c.name, c.description]))

  useEffect(() => {
    const filled = items.filter((c) => c.name.trim())
    if (filled.length === 0) return
    let cancelled = false
    const timer = setTimeout(() => {
      apiFetch<{ warnings: Warning[] }>('/criteria/check', {
        method: 'POST',
        body: JSON.stringify({ criteria: toPayload(filled) }),
      })
        .then((r) => {
          if (cancelled) return
          // The server indexes into `filled`; map back to positions in `items`.
          const positions = items.flatMap((c, i) => (c.name.trim() ? [i] : []))
          setWarnings(r.warnings.map((w) => ({ ...w, index: positions[w.index] })))
        })
        .catch(() => {
          /* the save step re-checks on the server, so a failed hint is harmless */
        })
    }, 500)
    return () => {
      cancelled = true
      clearTimeout(timer)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [signature])

  return items.some((c) => c.name.trim()) ? warnings : []
}
