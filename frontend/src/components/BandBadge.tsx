import { bandClass, type Card } from '../recruiter/types'

export default function BandBadge({ c }: { c: Pick<Card, 'band' | 'ai_band' | 'overridden'> }) {
  if (!c.band) return <span className="text-slate-400">Not scored</span>
  return (
    <span className="inline-flex items-center gap-1">
      <span className={`rounded px-2 py-0.5 text-xs font-medium ${bandClass(c.band)}`}>{c.band}</span>
      {c.overridden && (
        <span className="text-xs text-slate-500" title={`AI said: ${c.ai_band ?? 'n/a'}`}>
          (set by a person)
        </span>
      )}
    </span>
  )
}
