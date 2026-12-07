import { useQuery } from '@tanstack/react-query'
import { Link, useParams, useSearchParams } from 'react-router-dom'

import { apiFetch } from '../api'
import BandBadge from '../components/BandBadge'
import Notice, { WakingUp } from '../components/Notice'
import type { Card } from '../recruiter/types'

type Cmp = {
  candidates: Card[]
  criteria: {
    criterion_id: string
    name: string
    weight: number
    must_have: boolean
    cells: { candidate_id: string; effective_rating: number | null; must_have_status: string | null; quote: string | null }[]
  }[]
}

export default function Compare() {
  const { jobId } = useParams()
  const [params] = useSearchParams()
  const ids = params.getAll('ids')
  const cmp = useQuery({
    queryKey: ['compare', jobId, ids.join(',')],
    queryFn: () => apiFetch<Cmp>(`/jobs/${jobId}/compare?${ids.map((i) => `ids=${i}`).join('&')}`),
    enabled: ids.length >= 2,
  })
  return (
    <div className="space-y-4">
      <p className="text-sm">
        <Link to={`/jobs/${jobId}/candidates`} className="text-sky-700 hover:underline">
          ← Back to candidates
        </Link>
      </p>
      <h1 className="text-2xl font-bold">Compare candidates</h1>
      {ids.length < 2 && <Notice tone="warn">Pick 2 to 4 candidates on the Candidates tab first.</Notice>}
      {cmp.isPending && ids.length >= 2 && <WakingUp />}
      {cmp.isError && <Notice tone="error">{cmp.error.message}</Notice>}
      {cmp.data && (
        <div className="overflow-x-auto rounded-lg border border-slate-200 bg-white">
          <table className="w-full min-w-[36rem] text-left text-sm">
            <thead className="bg-slate-50">
              <tr>
                <th className="px-3 py-2">Criterion</th>
                {cmp.data.candidates.map((c) => (
                  <th key={c.id} className="px-3 py-2 align-top">
                    <Link to={`/candidates/${c.id}`} className="text-sky-800 hover:underline">
                      {c.name}
                    </Link>
                    <div className="font-normal">
                      Score {c.total ?? '—'} · <BandBadge c={c} />
                    </div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {cmp.data.criteria.map((row) => (
                <tr key={row.criterion_id}>
                  <th scope="row" className="px-3 py-2 align-top font-medium">
                    {row.name}
                    <div className="text-xs font-normal text-slate-500">
                      weight {row.weight}
                      {row.must_have ? ' · must-have' : ''}
                    </div>
                  </th>
                  {row.cells.map((cell) => (
                    <td key={cell.candidate_id} className="px-3 py-2 align-top">
                      <span className="font-semibold">{cell.effective_rating ?? '—'}/4</span>
                      {cell.must_have_status && <span className="ml-2 text-xs text-slate-600">{cell.must_have_status.replace('_', ' ')}</span>}
                      {cell.quote && <blockquote className="mt-1 text-xs italic text-slate-600">“{cell.quote}”</blockquote>}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
