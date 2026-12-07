import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'

import { apiFetch } from '../api'
import { useMe } from '../auth/AuthContext'
import Notice, { WakingUp } from '../components/Notice'

type Job = {
  id: string
  title: string
  category: string | null
  status: string
  criteria_count: number
}

export default function Jobs() {
  const me = useMe()
  const canCreate = me.data?.role === 'admin' || me.data?.role === 'recruiter'
  const jobs = useQuery({ queryKey: ['jobs'], queryFn: () => apiFetch<Job[]>('/jobs') })

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">Jobs</h1>
        {canCreate && (
          <Link to="/jobs/new" className="rounded bg-slate-900 px-3 py-1.5 text-sm text-white">
            New job
          </Link>
        )}
      </div>
      {jobs.isPending && <WakingUp />}
      {jobs.isError && <Notice tone="error">Could not load jobs. {jobs.error.message}</Notice>}
      {jobs.data && jobs.data.length === 0 && (
        <Notice>No jobs yet. {canCreate ? 'Create your first job to start screening.' : ''}</Notice>
      )}
      <ul className="divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white">
        {jobs.data?.map((j) => (
          <li key={j.id} className="flex items-center justify-between px-4 py-3">
            <Link to={`/jobs/${j.id}`} className="font-medium text-sky-800 hover:underline">
              {j.title}
            </Link>
            <span className="text-sm text-slate-500">
              {j.category ?? '—'} · {j.criteria_count} criteria
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}
