import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useParams } from 'react-router-dom'

import { apiFetch } from '../api'
import { useMe } from '../auth/AuthContext'
import BandBadge from '../components/BandBadge'
import JobNav from '../components/JobNav'
import Notice, { WakingUp } from '../components/Notice'
import { STAGES, STAGE_LABEL, type Card, type Stage } from '../recruiter/types'

type BoardData = { blind_mode: boolean; stages: Record<Stage, Card[]> }

export default function Board() {
  const { jobId } = useParams()
  const queryClient = useQueryClient()
  const me = useMe()
  const canMove = me.data?.role === 'admin' || me.data?.role === 'recruiter'
  const board = useQuery({
    queryKey: ['board', jobId],
    queryFn: () => apiFetch<BoardData>(`/jobs/${jobId}/board`),
  })
  const move = useMutation({
    mutationFn: ({ id, stage }: { id: string; stage: Stage }) =>
      apiFetch<unknown>(`/candidates/${id}/stage`, { method: 'POST', body: JSON.stringify({ stage }) }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['board', jobId] })
      void queryClient.invalidateQueries({ queryKey: ['candidates', jobId] })
    },
  })

  return (
    <div className="space-y-4">
      <JobNav jobId={jobId ?? ''} />
      <h1 className="text-2xl font-bold">Pipeline</h1>
      <p className="text-sm text-slate-600">
        Only a person moves candidates between stages; the system never rejects anyone.
      </p>
      {board.isPending && <WakingUp />}
      {board.isError && <Notice tone="error">Could not load the pipeline. {board.error.message}</Notice>}
      {move.isError && <Notice tone="error">Could not move the candidate. {move.error.message}</Notice>}
      {board.data?.blind_mode && <Notice>Blind mode is on: names show once a candidate is shortlisted.</Notice>}
      {board.data && (
        <div className="flex gap-3 overflow-x-auto pb-2">
          {STAGES.map((stage) => {
            const cards = board.data.stages[stage]
            return (
              <section key={stage} aria-label={STAGE_LABEL[stage]} className="w-64 shrink-0 rounded-lg bg-slate-100 p-2">
                <h2 className="mb-2 flex justify-between px-1 text-sm font-semibold">
                  {STAGE_LABEL[stage]}
                  <span className="font-normal text-slate-500">{cards.length}</span>
                </h2>
                <ul className="space-y-2">
                  {cards.length === 0 && <li className="px-1 text-xs text-slate-500">Empty</li>}
                  {cards.map((c) => (
                    <li key={c.id} className="space-y-1 rounded border border-slate-200 bg-white p-2 text-sm">
                      <div className="flex justify-between gap-2">
                        <Link to={`/candidates/${c.id}`} className="font-medium text-sky-800 hover:underline">
                          {c.name}
                        </Link>
                        <span className="font-semibold">{c.total ?? '—'}</span>
                      </div>
                      <BandBadge c={c} />
                      {canMove && (
                        <select
                          aria-label={`Move ${c.name}`}
                          className="mt-1 w-full rounded border border-slate-300 px-1 py-1 text-xs"
                          value={c.stage}
                          onChange={(e) => move.mutate({ id: c.id, stage: e.target.value as Stage })}
                        >
                          {STAGES.map((s) => (
                            <option key={s} value={s}>
                              {STAGE_LABEL[s]}
                            </option>
                          ))}
                        </select>
                      )}
                    </li>
                  ))}
                </ul>
              </section>
            )
          })}
        </div>
      )}
    </div>
  )
}
