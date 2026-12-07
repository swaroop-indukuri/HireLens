import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'

import { ApiError, apiFetch } from '../api'
import { useMe } from '../auth/AuthContext'
import CriteriaEditor from '../components/CriteriaEditor'
import JobDashboard from '../components/JobDashboard'
import JobNav from '../components/JobNav'
import Notice, { WakingUp } from '../components/Notice'
import ResumeUpload from '../components/ResumeUpload'
import { toDrafts, toPayload, type ApiCriterion, type CriterionDraft } from '../jobs/types'
import { useProtectedCheck } from '../jobs/useProtectedCheck'

type Job = {
  id: string
  title: string
  category: string | null
  description: string
  criteria: (ApiCriterion & { position: number })[]
}

export default function JobDetail() {
  const { jobId } = useParams()
  const job = useQuery({
    queryKey: ['job', jobId],
    queryFn: () => apiFetch<Job>(`/jobs/${jobId}`),
  })

  if (job.isPending) return <WakingUp />
  if (job.isError) {
    const notFound = job.error instanceof ApiError && job.error.status === 404
    return (
      <Notice tone="error">{notFound ? 'That job does not exist.' : job.error.message}</Notice>
    )
  }
  // `dataUpdatedAt` in the key resets the editor to the saved criteria after each refetch.
  return (
    <div className="space-y-10">
      <JobNav jobId={job.data.id} />
      <JobDashboard jobId={job.data.id} />
      <JobView key={job.dataUpdatedAt} job={job.data} />
      <ResumeUpload jobId={job.data.id} hasCriteria={job.data.criteria.length > 0} />
    </div>
  )
}

function JobView({ job: data }: { job: Job }) {
  const jobId = data.id
  const queryClient = useQueryClient()
  const me = useMe()
  const canEdit = me.data?.role === 'admin' || me.data?.role === 'recruiter'
  const [items, setItems] = useState<CriterionDraft[]>(() => toDrafts(data.criteria))
  const [dirty, setDirty] = useState(false)
  const [acknowledged, setAcknowledged] = useState(false)
  const warnings = useProtectedCheck(items)

  const save = useMutation({
    mutationFn: () =>
      apiFetch<unknown>(`/jobs/${jobId}/criteria`, {
        method: 'PUT',
        body: JSON.stringify({
          criteria: toPayload(items.filter((c) => c.name.trim())),
          acknowledge_protected: acknowledged,
        }),
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['job', jobId] })
      void queryClient.invalidateQueries({ queryKey: ['jobs'] })
    },
  })

  return (
    <div className="space-y-6">
      <p className="text-sm">
        <Link to="/jobs" className="text-sky-700 hover:underline">
          ← All jobs
        </Link>
      </p>
      <div>
        <h1 className="text-2xl font-bold">{data.title}</h1>
        <p className="text-sm text-slate-500">{data.category ?? 'No category'}</p>
      </div>
      {data.description && (
        <details className="rounded-lg border border-slate-200 bg-white p-3 text-sm">
          <summary className="cursor-pointer font-medium">Job description</summary>
          <p className="mt-2 whitespace-pre-wrap">{data.description}</p>
        </details>
      )}

      <section className="space-y-3">
        <h2 className="text-lg font-semibold">Role profile: criteria and weights</h2>
        <p className="text-sm text-slate-600">
          The AI rates each criterion and quotes evidence. The total score is calculated from these
          weights, so changing a weight re-ranks candidates without another AI call.
        </p>
        <CriteriaEditor
          items={items}
          warnings={warnings}
          readOnly={!canEdit}
          onChange={(next) => {
            setItems(next)
            setDirty(true)
            save.reset()
          }}
        />
      </section>

      {canEdit && warnings.length > 0 && (
        <Notice tone="warn">
          <label className="flex items-start gap-2">
            <input
              type="checkbox"
              checked={acknowledged}
              onChange={(e) => setAcknowledged(e.target.checked)}
            />
            <span>Some criteria refer to a protected attribute. I understand, save anyway.</span>
          </label>
        </Notice>
      )}
      {save.isError && <Notice tone="error">{save.error.message}</Notice>}
      {save.isSuccess && !dirty && <Notice>Saved.</Notice>}
      {canEdit && (
        <button
          type="button"
          className="rounded bg-emerald-700 px-4 py-2 text-white disabled:opacity-50"
          disabled={!dirty || save.isPending || (warnings.length > 0 && !acknowledged)}
          onClick={() => save.mutate()}
        >
          {save.isPending ? 'Saving…' : 'Save criteria'}
        </button>
      )}
    </div>
  )
}
