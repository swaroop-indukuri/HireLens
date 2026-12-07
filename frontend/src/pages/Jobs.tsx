import { useQuery } from '@tanstack/react-query'

import { apiFetch } from '../api'
import Notice, { WakingUp } from '../components/Notice'

type Job = { id: string; title: string; category: string | null; status: string }

export default function Jobs() {
  const jobs = useQuery({ queryKey: ['jobs'], queryFn: () => apiFetch<Job[]>('/jobs') })

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold">Jobs</h1>
      {jobs.isPending && <WakingUp />}
      {jobs.isError && <Notice tone="error">Could not load jobs. {jobs.error.message}</Notice>}
      {jobs.data && jobs.data.length === 0 && (
        <Notice>No jobs yet. Job creation arrives in the next step.</Notice>
      )}
      <ul className="divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white">
        {jobs.data?.map((j) => (
          <li key={j.id} className="flex items-center justify-between px-4 py-3">
            <span className="font-medium">{j.title}</span>
            <span className="text-sm text-slate-500">{j.category ?? '—'}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}
