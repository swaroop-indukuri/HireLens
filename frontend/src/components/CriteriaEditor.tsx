import { blankCriterion, CRITERION_TYPES, type CriterionDraft, type Warning } from '../jobs/types'

type Props = {
  items: CriterionDraft[]
  onChange: (items: CriterionDraft[]) => void
  warnings: Warning[]
  readOnly?: boolean
}

export default function CriteriaEditor({ items, onChange, warnings, readOnly = false }: Props) {
  const total = items.reduce((s, c) => s + c.weight, 0)
  const update = (key: string, patch: Partial<CriterionDraft>) =>
    onChange(items.map((c) => (c.key === key ? { ...c, ...patch } : c)))

  return (
    <div className="space-y-3">
      {items.length === 0 && (
        <p className="rounded-lg border border-dashed border-slate-300 p-4 text-sm text-slate-500">
          No criteria yet. Draft them from the description, start from a template, or add one by hand.
        </p>
      )}
      {items.map((c, i) => {
        const mine = warnings.filter((w) => w.index === i)
        const share = total > 0 ? Math.round((c.weight / total) * 100) : 0
        return (
          <fieldset
            key={c.key}
            className={`space-y-2 rounded-lg border bg-white p-3 ${mine.length ? 'border-amber-400' : 'border-slate-200'}`}
          >
            <legend className="sr-only">Criterion {i + 1}</legend>
            <div className="flex flex-wrap gap-2">
              <input
                aria-label={`Criterion ${i + 1} name`}
                className="min-w-0 flex-1 rounded border border-slate-300 px-2 py-1"
                placeholder="e.g. CNC machine maintenance"
                value={c.name}
                maxLength={200}
                disabled={readOnly}
                onChange={(e) => update(c.key, { name: e.target.value })}
              />
              <select
                aria-label={`Criterion ${i + 1} type`}
                className="rounded border border-slate-300 px-2 py-1"
                value={c.type}
                disabled={readOnly}
                onChange={(e) => update(c.key, { type: e.target.value as CriterionDraft['type'] })}
              >
                {CRITERION_TYPES.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
            </div>
            <textarea
              aria-label={`Criterion ${i + 1} proof`}
              className="w-full rounded border border-slate-300 px-2 py-1 text-sm"
              placeholder="What counts as proof on a resume?"
              rows={2}
              maxLength={1000}
              value={c.description}
              disabled={readOnly}
              onChange={(e) => update(c.key, { description: e.target.value })}
            />
            <div className="flex flex-wrap items-center gap-4 text-sm">
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={c.must_have}
                  disabled={readOnly}
                  onChange={(e) => update(c.key, { must_have: e.target.checked })}
                />
                Must-have
              </label>
              <label className="flex items-center gap-2">
                Weight
                <input
                  type="range"
                  min={1}
                  max={10}
                  aria-label={`Criterion ${i + 1} weight`}
                  value={c.weight}
                  disabled={readOnly}
                  onChange={(e) => update(c.key, { weight: Number(e.target.value) })}
                />
                <span className="w-6 text-right font-medium">{c.weight}</span>
              </label>
              <span className="text-slate-500">{share}% of the score</span>
              {!readOnly && (
                <button
                  type="button"
                  className="ml-auto text-red-700 hover:underline"
                  onClick={() => onChange(items.filter((x) => x.key !== c.key))}
                >
                  Remove
                  <span className="sr-only"> criterion {i + 1}</span>
                </button>
              )}
            </div>
            {mine.map((w) => (
              <p key={w.attribute} role="alert" className="rounded bg-amber-50 p-2 text-sm text-amber-900">
                {w.message}
              </p>
            ))}
          </fieldset>
        )
      })}
      {!readOnly && (
        <button
          type="button"
          className="rounded border border-slate-300 bg-white px-3 py-1.5 text-sm hover:bg-slate-50"
          onClick={() => onChange([...items, blankCriterion()])}
        >
          + Add criterion
        </button>
      )}
    </div>
  )
}
