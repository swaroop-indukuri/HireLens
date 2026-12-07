import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'

import { ApiError, apiFetch, downloadFile } from '../api'
import BandBadge from '../components/BandBadge'
import JobNav from '../components/JobNav'
import Notice, { WakingUp } from '../components/Notice'
import { BANDS, STAGES, STAGE_LABEL, type Page } from '../recruiter/types'

const FILTER_KEYS = ['q', 'band', 'stage', 'must_have', 'flagged', 'min_score', 'sort', 'order', 'page']

export default function Candidates() {
  const { jobId } = useParams()
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const [picked, setPicked] = useState<string[]>([])
  const [exportError, setExportError] = useState<string | null>(null)

  const query = new URLSearchParams()
  FILTER_KEYS.forEach((k) => {
    const v = params.get(k)
    if (v) query.set(k, v)
  })
  const list = useQuery({
    queryKey: ['candidates', jobId, query.toString()],
    queryFn: () => apiFetch<Page>(`/jobs/${jobId}/candidates?${query.toString()}`),
    placeholderData: (prev) => prev,
  })

  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params)
    if (value) next.set(key, value)
    else next.delete(key)
    if (key !== 'page') next.delete('page')
    setParams(next, { replace: true })
  }
  const toggle = (id: string) =>
    setPicked((p) => (p.includes(id) ? p.filter((x) => x !== id) : p.length < 4 ? [...p, id] : p))
  const exportAs = (format: 'csv' | 'xlsx') =>
    downloadFile(`/jobs/${jobId}/export?format=${format}`, `candidates.${format}`).catch((e) =>
      setExportError(e instanceof Error ? e.message : 'Export failed'),
    )

  const page = list.data
  return (
    <div className="space-y-4">
      <JobNav jobId={jobId ?? ''} />
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-2xl font-bold">Candidates</h1>
        <div className="flex flex-wrap gap-2 text-sm">
          <button
            type="button"
            className="rounded border border-slate-300 bg-white px-3 py-1.5 disabled:opacity-50"
            disabled={picked.length < 2}
            onClick={() => navigate(`/jobs/${jobId}/compare?${picked.map((i) => `ids=${i}`).join('&')}`)}
          >
            Compare ({picked.length}/4)
          </button>
          <button type="button" className="rounded border border-slate-300 bg-white px-3 py-1.5" onClick={() => void exportAs('csv')}>
            Export CSV
          </button>
          <button type="button" className="rounded border border-slate-300 bg-white px-3 py-1.5" onClick={() => void exportAs('xlsx')}>
            Export Excel
          </button>
        </div>
      </div>
      {exportError && <Notice tone="error">{exportError}</Notice>}

      <form className="grid gap-2 sm:grid-cols-3 lg:grid-cols-6" onSubmit={(e) => e.preventDefault()}>
        <input
          aria-label="Search"
          type="search"
          placeholder="Search skills, notes, text…"
          className="rounded border border-slate-300 px-2 py-1.5 sm:col-span-2"
          defaultValue={params.get('q') ?? ''}
          onChange={(e) => set('q', e.target.value)}
        />
        <select aria-label="Band" className="rounded border border-slate-300 px-2 py-1.5" value={params.get('band') ?? ''} onChange={(e) => set('band', e.target.value)}>
          <option value="">Any band</option>
          {BANDS.map((b) => (
            <option key={b}>{b}</option>
          ))}
        </select>
        <select aria-label="Stage" className="rounded border border-slate-300 px-2 py-1.5" value={params.get('stage') ?? ''} onChange={(e) => set('stage', e.target.value)}>
          <option value="">Any stage</option>
          {STAGES.map((s) => (
            <option key={s} value={s}>
              {STAGE_LABEL[s]}
            </option>
          ))}
        </select>
        <select aria-label="Must-haves" className="rounded border border-slate-300 px-2 py-1.5" value={params.get('must_have') ?? ''} onChange={(e) => set('must_have', e.target.value)}>
          <option value="">Any must-have status</option>
          <option value="all_met">All must-haves met</option>
          <option value="unclear">Some unclear</option>
          <option value="unmet">Some not met</option>
        </select>
        <select
          aria-label="Sort"
          className="rounded border border-slate-300 px-2 py-1.5"
          value={`${params.get('sort') ?? 'score'}:${params.get('order') ?? 'desc'}`}
          onChange={(e) => {
            const [s, o] = e.target.value.split(':')
            const next = new URLSearchParams(params)
            next.set('sort', s)
            next.set('order', o)
            next.delete('page')
            setParams(next, { replace: true })
          }}
        >
          <option value="score:desc">Highest score</option>
          <option value="score:asc">Lowest score</option>
          <option value="name:asc">Name A–Z</option>
          <option value="newest:desc">Newest</option>
          <option value="stage:asc">Stage</option>
        </select>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={params.get('flagged') === 'true'} onChange={(e) => set('flagged', e.target.checked ? 'true' : '')} />
          Flagged only
        </label>
      </form>

      {list.isPending && <WakingUp />}
      {list.isError && (
        <Notice tone="error">
          {list.error instanceof ApiError && list.error.status === 404 ? 'That job does not exist.' : `Could not load candidates. ${list.error.message}`}
        </Notice>
      )}
      {page?.blind_mode && (
        <Notice>Blind mode is on: names and contact details are hidden until a candidate is shortlisted.</Notice>
      )}
      {page && page.items.length === 0 && (
        <Notice>
          {FILTER_KEYS.some((k) => k !== 'page' && params.get(k))
            ? 'No candidates match these filters.'
            : 'No scored candidates yet. Upload resumes on the Overview tab.'}
        </Notice>
      )}

      {page && page.items.length > 0 && (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
          <table className="w-full min-w-[40rem] text-left text-sm">
            <thead className="bg-slate-50 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-3 py-2">
                  <span className="sr-only">Compare</span>
                </th>
                <th className="px-3 py-2">Candidate</th>
                <th className="px-3 py-2">Score</th>
                <th className="px-3 py-2">Band</th>
                <th className="px-3 py-2">Stage</th>
                <th className="px-3 py-2">Notes for you</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {page.items.map((c) => (
                <tr key={c.id}>
                  <td className="px-3 py-2">
                    <input
                      type="checkbox"
                      aria-label={`Compare ${c.name}`}
                      checked={picked.includes(c.id)}
                      disabled={!picked.includes(c.id) && picked.length >= 4}
                      onChange={() => toggle(c.id)}
                    />
                  </td>
                  <td className="px-3 py-2">
                    <Link to={`/candidates/${c.id}`} className="font-medium text-sky-800 hover:underline">
                      {c.name}
                    </Link>
                    <div className="text-xs text-slate-500">{c.skills.join(', ')}</div>
                  </td>
                  <td className="px-3 py-2 font-semibold">{c.total ?? '—'}</td>
                  <td className="px-3 py-2">
                    <BandBadge c={c} />
                  </td>
                  <td className="px-3 py-2">{STAGE_LABEL[c.stage]}</td>
                  <td className="space-x-1 px-3 py-2 text-xs">
                    {c.unclear_must_haves > 0 && <span className="rounded bg-amber-100 px-1.5 py-0.5 text-amber-900">{c.unclear_must_haves} must-have unclear</span>}
                    {c.unmet_must_haves > 0 && <span className="rounded bg-red-100 px-1.5 py-0.5 text-red-900">{c.unmet_must_haves} must-have not met</span>}
                    {c.flag_count > 0 && <span className="rounded bg-red-100 px-1.5 py-0.5 text-red-900">⚑ {c.flag_count} flag{c.flag_count > 1 ? 's' : ''}</span>}
                    {c.stale && <span className="rounded bg-slate-100 px-1.5 py-0.5">criteria changed</span>}
                    {c.tags.map((t) => (
                      <span key={t} className="rounded bg-slate-100 px-1.5 py-0.5">{t}</span>
                    ))}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {page && page.pages > 1 && (
        <div className="flex items-center justify-between text-sm">
          <button type="button" className="rounded border border-slate-300 bg-white px-3 py-1.5 disabled:opacity-50" disabled={page.page <= 1} onClick={() => set('page', String(page.page - 1))}>
            Previous
          </button>
          <span>
            Page {page.page} of {page.pages} · {page.total} candidates
          </span>
          <button type="button" className="rounded border border-slate-300 bg-white px-3 py-1.5 disabled:opacity-50" disabled={page.page >= page.pages} onClick={() => set('page', String(page.page + 1))}>
            Next
          </button>
        </div>
      )}
    </div>
  )
}
