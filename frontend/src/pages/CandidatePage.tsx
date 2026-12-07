import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'

import { API_URL, ApiError, apiFetch } from '../api'
import { useMe } from '../auth/AuthContext'
import BandBadge from '../components/BandBadge'
import Highlighted from '../components/Highlighted'
import Notice, { WakingUp } from '../components/Notice'
import { BANDS, STAGES, STAGE_LABEL, type Detail, type Stage } from '../recruiter/types'

export default function CandidatePage() {
  const { candidateId } = useParams()
  const queryClient = useQueryClient()
  const me = useMe()
  const canWrite = me.data?.role === 'admin' || me.data?.role === 'recruiter'
  const key = ['candidate', candidateId]
  const cand = useQuery({ queryKey: key, queryFn: () => apiFetch<Detail>(`/candidates/${candidateId}`) })
  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: key })
    void queryClient.invalidateQueries({ queryKey: ['candidates'] })
    void queryClient.invalidateQueries({ queryKey: ['board'] })
  }
  const post = <T,>(path: string, body: unknown, method = 'POST') =>
    apiFetch<T>(`/candidates/${candidateId}${path}`, { method, body: JSON.stringify(body) })

  const setStage = useMutation({ mutationFn: (stage: Stage) => post('/stage', { stage }), onSuccess: refresh })
  const [note, setNote] = useState('')
  const addNote = useMutation({
    mutationFn: () => post('/notes', { body: note }),
    onSuccess: () => {
      setNote('')
      refresh()
    },
  })
  const [tagText, setTagText] = useState('')
  const setTags = useMutation({
    mutationFn: (tags: string[]) => post('/tags', { tags }, 'PUT'),
    onSuccess: () => {
      setTagText('')
      refresh()
    },
  })
  const [ovBand, setOvBand] = useState('Possible')
  const [ovReason, setOvReason] = useState('')
  const override = useMutation({
    mutationFn: () => post('/override', { band: ovBand, reason: ovReason }),
    onSuccess: () => {
      setOvReason('')
      refresh()
    },
  })
  const clearOverride = useMutation({
    mutationFn: () => apiFetch<unknown>(`/candidates/${candidateId}/override`, { method: 'DELETE' }),
    onSuccess: refresh,
  })
  const questions = useMutation({
    mutationFn: (refreshQs: boolean) =>
      post<unknown>(`/interview-questions${refreshQs ? '?refresh=true' : ''}`, undefined),
    onSuccess: refresh,
  })
  const openFile = useMutation({
    mutationFn: () => apiFetch<{ url: string }>(`/candidates/${candidateId}/file-link`),
    onSuccess: (r) => window.open(`${API_URL}${r.url}`, '_blank', 'noopener'),
  })

  if (cand.isPending) return <WakingUp />
  if (cand.isError) {
    const gone = cand.error instanceof ApiError && cand.error.status === 404
    return <Notice tone="error">{gone ? 'That candidate does not exist.' : cand.error.message}</Notice>
  }
  const c = cand.data
  const highlights = c.resume.highlights

  return (
    <div className="space-y-6">
      <p className="text-sm">
        <Link to={`/jobs/${c.job_id}/candidates`} className="text-sky-700 hover:underline">
          ← {c.job_title}: all candidates
        </Link>
      </p>

      <header className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1">
          <h1 className="text-2xl font-bold">{c.name}</h1>
          {c.contact ? (
            <p className="text-sm text-slate-600">
              {[c.contact.email, c.contact.phone].filter(Boolean).join(' · ') || 'No contact details found'}
            </p>
          ) : (
            <p className="text-sm text-slate-600">Blind mode: contact details show once shortlisted.</p>
          )}
          <div className="flex flex-wrap items-center gap-3">
            <span className="text-3xl font-bold">{c.total ?? '—'}</span>
            <BandBadge c={c} />
          </div>
          {c.override && (
            <p className="text-sm text-slate-700">
              Set by a person: <strong>{c.override.band}</strong>. Reason: {c.override.reason}. The AI score is unchanged.
            </p>
          )}
        </div>
        <div className="space-y-2 text-sm">
          <label className="block">
            Stage
            <select
              className="ml-2 rounded border border-slate-300 px-2 py-1"
              value={c.stage}
              disabled={!canWrite || setStage.isPending}
              onChange={(e) => setStage.mutate(e.target.value as Stage)}
            >
              {STAGES.map((s) => (
                <option key={s} value={s}>
                  {STAGE_LABEL[s]}
                </option>
              ))}
            </select>
          </label>
          <div>
            {c.resume.can_download ? (
              <button type="button" className="rounded border border-slate-300 bg-white px-3 py-1.5" onClick={() => openFile.mutate()}>
                Open original file
              </button>
            ) : (
              <span className="text-slate-500">{c.blind_mode && !c.revealed ? 'Original file opens once shortlisted' : 'No original file'}</span>
            )}
          </div>
        </div>
      </header>

      {setStage.isError && <Notice tone="error">{setStage.error.message}</Notice>}
      {openFile.isError && <Notice tone="error">{openFile.error.message}</Notice>}
      {c.stale && <Notice tone="warn">Criteria were added after this resume was screened. Re-upload it to rate the new criteria.</Notice>}
      {c.flags.length > 0 && (
        <Notice tone="warn">
          <p className="font-medium">Flags for your attention (they never change the score):</p>
          <ul className="list-disc pl-5">
            {c.flags.map((f, i) => (
              <li key={i}>
                {f.kind.replace('_', ' ')}: {f.detail}
              </li>
            ))}
          </ul>
        </Notice>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <section aria-label="Score breakdown" className="space-y-3">
          <h2 className="text-lg font-semibold">Why this score</h2>
          {c.criteria.map((b) => (
            <article key={b.criterion_id} className="space-y-1 rounded-lg border border-slate-200 bg-white p-3 text-sm">
              <div className="flex justify-between gap-2">
                <h3 className="font-medium">
                  {b.name} {b.must_have && <span className="text-xs text-amber-800">must-have</span>}
                </h3>
                <span className="font-semibold">
                  {b.effective_rating ?? '—'}/4 <span className="font-normal text-slate-500">· weight {b.weight}</span>
                </span>
              </div>
              {b.must_have_status && <p className="text-xs">Must-have: {b.must_have_status.replace('_', ' ')}</p>}
              {b.flags.includes('unverified_evidence') && (
                <p className="text-xs text-amber-800">The AI’s quote could not be found in the resume, so this counts as 0.</p>
              )}
              {b.evidence.length === 0 && <p className="text-xs text-slate-500">No evidence quoted.</p>}
              {b.evidence.map((e, i) => (
                <blockquote key={i} className={`border-l-2 pl-2 text-xs italic ${e.verified ? 'border-emerald-500' : 'border-red-400 text-red-800'}`}>
                  “{e.quote}” {!e.verified && <span className="not-italic">(not found in resume)</span>}
                </blockquote>
              ))}
            </article>
          ))}
        </section>

        <section aria-label="Resume text" className="space-y-2">
          <h2 className="text-lg font-semibold">Resume (personal details removed)</h2>
          <div className="max-h-[70vh] overflow-auto rounded-lg border border-slate-200 bg-white p-3">
            {c.resume.text ? <Highlighted text={c.resume.text} spans={highlights} /> : <p className="text-sm text-slate-500">No text stored.</p>}
          </div>
          <p className="text-xs text-slate-500">Highlighted passages are the evidence behind the ratings.</p>
        </section>
      </div>

      {canWrite && (
        <section className="space-y-2 rounded-lg border border-slate-200 bg-white p-4">
          <h2 className="text-lg font-semibold">Your decision</h2>
          <p className="text-sm text-slate-600">
            You can set a different band than the AI’s. A reason is required and is recorded; the AI score stays visible.
          </p>
          <div className="flex flex-wrap items-end gap-2 text-sm">
            <label>
              Band
              <select className="ml-2 rounded border border-slate-300 px-2 py-1" value={ovBand} onChange={(e) => setOvBand(e.target.value)}>
                {BANDS.map((b) => (
                  <option key={b}>{b}</option>
                ))}
              </select>
            </label>
            <label className="min-w-[14rem] flex-1">
              Reason
              <input className="mt-1 w-full rounded border border-slate-300 px-2 py-1" value={ovReason} onChange={(e) => setOvReason(e.target.value)} placeholder="At least 10 characters" />
            </label>
            <button type="button" className="rounded bg-slate-900 px-3 py-1.5 text-white disabled:opacity-50" disabled={ovReason.trim().length < 10 || override.isPending} onClick={() => override.mutate()}>
              Set band
            </button>
            {c.override && (
              <button type="button" className="rounded border border-slate-300 px-3 py-1.5" onClick={() => clearOverride.mutate()}>
                Remove my override
              </button>
            )}
          </div>
          {override.isError && <Notice tone="error">{override.error.message}</Notice>}
        </section>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="space-y-2">
          <h2 className="text-lg font-semibold">Tags</h2>
          <div className="flex flex-wrap gap-2">
            {c.tags.map((t) => (
              <span key={t} className="rounded bg-slate-100 px-2 py-0.5 text-sm">
                {t}
                {canWrite && (
                  <button type="button" aria-label={`Remove tag ${t}`} className="ml-1 text-slate-500" onClick={() => setTags.mutate(c.tags.filter((x) => x !== t))}>
                    ×
                  </button>
                )}
              </span>
            ))}
            {c.tags.length === 0 && <span className="text-sm text-slate-500">No tags.</span>}
          </div>
          {canWrite && (
            <form
              className="flex gap-2 text-sm"
              onSubmit={(e) => {
                e.preventDefault()
                if (tagText.trim()) setTags.mutate([...c.tags, tagText])
              }}
            >
              <input aria-label="New tag" className="rounded border border-slate-300 px-2 py-1" value={tagText} onChange={(e) => setTagText(e.target.value)} maxLength={30} />
              <button className="rounded border border-slate-300 px-3 py-1">Add tag</button>
            </form>
          )}
          {setTags.isError && <Notice tone="error">{setTags.error.message}</Notice>}

          <h2 className="pt-4 text-lg font-semibold">History</h2>
          <ul className="space-y-1 text-sm text-slate-700">
            {c.history.map((h, i) => (
              <li key={i}>
                {h.from ? `${STAGE_LABEL[h.from as Stage]} → ` : ''}
                {STAGE_LABEL[h.to as Stage]}
                {h.reason ? ` (${h.reason})` : ''}
              </li>
            ))}
          </ul>
        </section>

        <section className="space-y-2">
          <h2 className="text-lg font-semibold">Notes</h2>
          {canWrite && (
            <form
              className="space-y-2"
              onSubmit={(e) => {
                e.preventDefault()
                if (note.trim()) addNote.mutate()
              }}
            >
              <textarea aria-label="Add a note" className="w-full rounded border border-slate-300 px-2 py-1 text-sm" rows={3} maxLength={2000} value={note} onChange={(e) => setNote(e.target.value)} />
              <button className="rounded bg-slate-900 px-3 py-1.5 text-sm text-white disabled:opacity-50" disabled={!note.trim() || addNote.isPending}>
                Save note
              </button>
            </form>
          )}
          {c.notes.length === 0 && <p className="text-sm text-slate-500">No notes yet.</p>}
          <ul className="space-y-2">
            {c.notes.map((n) => (
              <li key={n.id} className="rounded border border-slate-200 bg-white p-2 text-sm">
                <p className="whitespace-pre-wrap">{n.body}</p>
                <p className="text-xs text-slate-500">
                  {n.author ?? 'Someone'} · {new Date(n.created_at).toLocaleString()}
                </p>
              </li>
            ))}
          </ul>
        </section>
      </div>

      <section className="space-y-2">
        <h2 className="text-lg font-semibold">Interview questions</h2>
        {!c.interview_questions && canWrite && (
          <button type="button" className="rounded border border-slate-300 bg-white px-3 py-1.5 text-sm disabled:opacity-50" disabled={questions.isPending} onClick={() => questions.mutate(false)}>
            {questions.isPending ? 'Writing questions…' : 'Suggest interview questions'}
          </button>
        )}
        {questions.isError && <Notice tone={questions.error instanceof ApiError && questions.error.status === 429 ? 'warn' : 'error'}>{questions.error.message}</Notice>}
        {c.interview_questions && (
          <>
            <ol className="list-decimal space-y-2 pl-5 text-sm">
              {c.interview_questions.map((q, i) => (
                <li key={i}>
                  <span className="font-medium">{q.question}</span>
                  <span className="block text-xs text-slate-500">
                    {q.topic}
                    {q.why ? ` — ${q.why}` : ''}
                  </span>
                </li>
              ))}
            </ol>
            {canWrite && (
              <button type="button" className="text-sm text-sky-700 hover:underline" onClick={() => questions.mutate(true)}>
                Write new questions
              </button>
            )}
          </>
        )}
      </section>
    </div>
  )
}
