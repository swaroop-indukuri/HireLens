import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { apiFetch } from '../api'
import { useMe } from '../auth/AuthContext'
import { BANDS, STAGES, STAGE_LABEL, type Card } from '../recruiter/types'
import Notice from './Notice'

type Dash = {
  candidates: number
  average_score: number | null
  by_band: Record<string, number>
  by_stage: Record<string, number>
  flagged: number
  needs_review: number
  overridden: number
  blind_mode: boolean
  top: Card[]
}

function Stat({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="rounded-lg border border-slate-200 bg-white p-3">
      <div className="text-2xl font-bold">{value}</div>
      <div className="text-xs text-slate-500">{label}</div>
    </div>
  )
}

export default function JobDashboard({ jobId }: { jobId: string }) {
  const queryClient = useQueryClient()
  const me = useMe()
  const canWrite = me.data?.role === 'admin' || me.data?.role === 'recruiter'
  const dash = useQuery({
    queryKey: ['dashboard', jobId],
    queryFn: () => apiFetch<Dash>(`/jobs/${jobId}/dashboard`),
  })
  const blind = useMutation({
    mutationFn: (on: boolean) =>
      apiFetch<unknown>(`/jobs/${jobId}/blind`, { method: 'PUT', body: JSON.stringify({ blind_mode: on }) }),
    onSuccess: () => {
      void queryClient.invalidateQueries()
    },
  })

  if (dash.isError) return <Notice tone="error">Could not load the dashboard. {dash.error.message}</Notice>
  if (!dash.data) return null
  const d = dash.data
  return (
    <section aria-label="Dashboard" className="space-y-3">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Stat label="Candidates scored" value={d.candidates} />
        <Stat label="Average score" value={d.average_score ?? '—'} />
        <Stat label="Need your review" value={d.needs_review} />
        <Stat label="Flagged resumes" value={d.flagged} />
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="rounded-lg border border-slate-200 bg-white p-3 text-sm">
          <h2 className="mb-1 font-semibold">By band</h2>
          {BANDS.map((b) => (
            <div key={b} className="flex justify-between">
              <span>{b}</span>
              <span>{d.by_band[b] ?? 0}</span>
            </div>
          ))}
        </div>
        <div className="rounded-lg border border-slate-200 bg-white p-3 text-sm">
          <h2 className="mb-1 font-semibold">By stage</h2>
          {STAGES.map((s) => (
            <div key={s} className="flex justify-between">
              <span>{STAGE_LABEL[s]}</span>
              <span>{d.by_stage[s] ?? 0}</span>
            </div>
          ))}
        </div>
      </div>
      <label className="flex items-start gap-2 text-sm">
        <input
          type="checkbox"
          checked={d.blind_mode}
          disabled={!canWrite || blind.isPending}
          onChange={(e) => blind.mutate(e.target.checked)}
        />
        <span>
          <strong>Blind mode</strong>: hide names and contact details, and keep original files closed, until a
          candidate is shortlisted.
        </span>
      </label>
    </section>
  )
}
