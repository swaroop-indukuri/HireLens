import { useQuery } from '@tanstack/react-query'

import { API_URL, fetchHealth } from '../api'

export default function Status() {
  const { data, error, isPending, isFetching, refetch } = useQuery({
    queryKey: ['health'],
    queryFn: fetchHealth,
    // Render's free tier sleeps; keep retrying while it wakes up (~30-60 s).
    retry: import.meta.env.MODE === 'test' ? false : 6,
    retryDelay: (n) => Math.min(2000 * 2 ** n, 15000),
  })

  let label: string
  let tone: string
  if (isPending) {
    label = 'Checking… the server may be waking up (up to a minute)'
    tone = 'bg-amber-100 text-amber-900'
  } else if (error) {
    label = 'API unreachable'
    tone = 'bg-red-100 text-red-900'
  } else if (data.status === 'ok') {
    label = 'API healthy'
    tone = 'bg-green-100 text-green-900'
  } else {
    label = 'API degraded'
    tone = 'bg-red-100 text-red-900'
  }

  return (
    <div>
      <h1 className="text-2xl font-bold">System status</h1>
      <div role="status" className={`mt-4 rounded-lg p-4 font-medium ${tone}`}>
        {label}
      </div>
      {data && (
        <dl className="mt-4 grid grid-cols-[max-content_1fr] gap-x-4 gap-y-1 text-sm">
          <dt className="text-slate-500">Database</dt>
          <dd>{data.database}</dd>
          <dt className="text-slate-500">Version</dt>
          <dd>{data.version}</dd>
          <dt className="text-slate-500">API</dt>
          <dd>{API_URL}</dd>
        </dl>
      )}
      <button
        onClick={() => refetch()}
        disabled={isFetching}
        className="mt-6 rounded-md bg-slate-900 px-4 py-2 text-sm text-white disabled:opacity-50"
      >
        Check again
      </button>
    </div>
  )
}
