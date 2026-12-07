import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRef } from 'react'

import { apiFetch } from '../api'
import { useMe } from '../auth/AuthContext'
import Notice from './Notice'

type UploadResult = {
  accepted: number
  duplicates: string[]
  rejected: { name: string; reason: string }[]
}
type Progress = {
  total: number
  counts: Record<string, number>
  finished: number
  percent: number
  paused_until: string | null
  active: boolean
}
type ResumeRow = {
  id: string
  filename: string
  status: string
  error: string | null
}

const LABEL: Record<string, string> = {
  queued: 'Waiting',
  running: 'Reading',
  done: 'Scored',
  failed: 'Failed',
  needs_attention: 'Needs attention',
  paused: 'Paused',
}
const TONE: Record<string, string> = {
  done: 'bg-emerald-100 text-emerald-900',
  failed: 'bg-red-100 text-red-900',
  needs_attention: 'bg-amber-100 text-amber-900',
  paused: 'bg-amber-100 text-amber-900',
}

export default function ResumeUpload({ jobId, hasCriteria }: { jobId: string; hasCriteria: boolean }) {
  const queryClient = useQueryClient()
  const me = useMe()
  const canWrite = me.data?.role === 'admin' || me.data?.role === 'recruiter'
  const input = useRef<HTMLInputElement>(null)

  const progress = useQuery({
    queryKey: ['progress', jobId],
    queryFn: () => apiFetch<Progress>(`/jobs/${jobId}/progress`),
    // Keep checking while anything is waiting; this also keeps the free server awake.
    refetchInterval: (q) => (q.state.data?.active ? 3000 : false),
  })
  const resumes = useQuery({
    queryKey: ['resumes', jobId],
    queryFn: () => apiFetch<ResumeRow[]>(`/jobs/${jobId}/resumes`),
    refetchInterval: () => (progress.data?.active ? 3000 : false),
  })

  const refresh = () => {
    void queryClient.invalidateQueries({ queryKey: ['progress', jobId] })
    void queryClient.invalidateQueries({ queryKey: ['resumes', jobId] })
  }

  const upload = useMutation({
    mutationFn: (files: File[]) => {
      const body = new FormData()
      files.forEach((f) => body.append('files', f))
      return apiFetch<UploadResult>(`/jobs/${jobId}/resumes`, { method: 'POST', body })
    },
    onSuccess: () => {
      if (input.current) input.current.value = ''
      refresh()
    },
  })
  const retry = useMutation({
    mutationFn: (id: string) => apiFetch<unknown>(`/resumes/${id}/retry`, { method: 'POST' }),
    onSuccess: refresh,
  })

  const p = progress.data
  return (
    <section className="space-y-4">
      <h2 className="text-lg font-semibold">Resumes</h2>

      {canWrite && (
        <div className="space-y-2 rounded-lg border border-slate-200 bg-white p-4">
          {!hasCriteria && (
            <Notice tone="warn">Save at least one criterion above before uploading resumes.</Notice>
          )}
          <label className="block text-sm font-medium">
            Upload PDF, DOCX or ZIP files
            <input
              ref={input}
              type="file"
              multiple
              accept=".pdf,.docx,.zip"
              className="mt-1 block text-sm font-normal"
              disabled={!hasCriteria || upload.isPending}
              onChange={(e) => {
                const files = Array.from(e.target.files ?? [])
                if (files.length) upload.mutate(files)
              }}
            />
          </label>
          <p className="text-xs text-slate-500">
            Up to 5 MB per file. Identical files are skipped. Personal details are removed before
            the AI sees a resume.
          </p>
          {upload.isPending && <Notice>Uploading…</Notice>}
          {upload.isError && <Notice tone="error">{upload.error.message}</Notice>}
          {upload.isSuccess && (
            <div className="space-y-1">
              <Notice>
                {upload.data.accepted} queued · {upload.data.duplicates.length} duplicate
                {upload.data.duplicates.length === 1 ? '' : 's'} skipped · {upload.data.rejected.length}{' '}
                rejected
              </Notice>
              {upload.data.rejected.length > 0 && (
                <ul className="list-disc pl-6 text-sm text-red-800">
                  {upload.data.rejected.map((r) => (
                    <li key={r.name + r.reason}>
                      {r.name}: {r.reason}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>
      )}

      {progress.isError && <Notice tone="error">Could not load progress. {progress.error.message}</Notice>}
      {p && p.total > 0 && (
        <div className="space-y-2">
          <div className="flex justify-between text-sm">
            <span>
              {p.finished} of {p.total} processed
            </span>
            <span>{p.percent}%</span>
          </div>
          <div
            role="progressbar"
            aria-label="Processing progress"
            aria-valuemin={0}
            aria-valuemax={100}
            aria-valuenow={p.percent}
            className="h-3 overflow-hidden rounded bg-slate-200"
          >
            <div className="h-full bg-emerald-600 transition-all" style={{ width: `${p.percent}%` }} />
          </div>
          {p.counts.paused > 0 && p.paused_until && (
            <Notice tone="warn">
              Paused: the daily AI limit was reached. Processing resumes around{' '}
              {new Date(p.paused_until).toLocaleString()}. Nothing is lost.
            </Notice>
          )}
          {p.counts.needs_attention > 0 && (
            <Notice tone="warn">
              {p.counts.needs_attention} file(s) need attention (for example scans with no text).
            </Notice>
          )}
        </div>
      )}
      {p && p.total === 0 && <Notice>No resumes yet.</Notice>}

      {resumes.data && resumes.data.length > 0 && (
        <ul className="divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white text-sm">
          {resumes.data.map((r) => (
            <li key={r.id} className="flex flex-wrap items-center gap-3 px-4 py-2">
              <span className="min-w-0 flex-1 truncate">{r.filename}</span>
              <span className={`rounded px-2 py-0.5 text-xs ${TONE[r.status] ?? 'bg-slate-100'}`}>
                {LABEL[r.status] ?? r.status}
              </span>
              {r.error && r.status !== 'done' && <span className="text-xs text-slate-600">{r.error}</span>}
              {canWrite && (r.status === 'failed' || r.status === 'needs_attention') && (
                <button
                  type="button"
                  className="text-sky-700 hover:underline"
                  onClick={() => retry.mutate(r.id)}
                >
                  Retry<span className="sr-only"> {r.filename}</span>
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
