import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'

import { ApiError, apiFetch } from '../api'
import CriteriaEditor from '../components/CriteriaEditor'
import Notice from '../components/Notice'
import {
  toDrafts,
  toPayload,
  type ApiCriterion,
  type CriterionDraft,
  type Template,
  type Warning,
} from '../jobs/types'
import { useProtectedCheck } from '../jobs/useProtectedCheck'

type Draft = { criteria: ApiCriterion[]; warnings: Warning[]; from_cache: boolean }
type Detail = { code?: string; message?: string; warnings?: Warning[]; resume_at?: string }

const detailOf = (e: unknown): Detail =>
  e instanceof ApiError && e.detail && typeof e.detail === 'object' ? (e.detail as Detail) : {}

export default function JobNew() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [title, setTitle] = useState('')
  const [category, setCategory] = useState('')
  const [description, setDescription] = useState('')
  const [items, setItems] = useState<CriterionDraft[]>([])
  const [acknowledged, setAcknowledged] = useState(false)
  const warnings = useProtectedCheck(items)

  const templates = useQuery({
    queryKey: ['templates'],
    queryFn: () => apiFetch<Template[]>('/templates'),
  })

  const draft = useMutation({
    mutationFn: () =>
      apiFetch<Draft>('/jobs/draft-criteria', {
        method: 'POST',
        body: JSON.stringify({ title, category: category || null, description }),
      }),
    onSuccess: (r) => {
      setItems(toDrafts(r.criteria))
      setAcknowledged(false)
    },
  })

  const save = useMutation({
    mutationFn: () =>
      apiFetch<{ id: string }>('/jobs', {
        method: 'POST',
        body: JSON.stringify({
          title,
          category: category || null,
          description,
          criteria: toPayload(items.filter((c) => c.name.trim())),
          acknowledge_protected: acknowledged,
        }),
      }),
    onSuccess: (job) => {
      void queryClient.invalidateQueries({ queryKey: ['jobs'] })
      navigate(`/jobs/${job.id}`)
    },
  })

  const applyTemplate = (key: string) => {
    const t = templates.data?.find((x) => x.key === key)
    if (!t) return
    if (!title) setTitle(t.title)
    if (!category) setCategory(t.category)
    if (!description) setDescription(t.description)
    setItems(toDrafts(t.criteria))
    setAcknowledged(false)
  }

  const draftError = detailOf(draft.error)
  const saveError = detailOf(save.error)
  const needsAck = warnings.length > 0 || saveError.code === 'protected_attribute'
  const canDraft = title.trim().length >= 2 && description.trim().length >= 20

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold">New job</h1>

      <section className="space-y-3">
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="block text-sm font-medium">
            Job title
            <input
              className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5 font-normal"
              value={title}
              maxLength={200}
              onChange={(e) => setTitle(e.target.value)}
            />
          </label>
          <label className="block text-sm font-medium">
            Category
            <input
              className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5 font-normal"
              value={category}
              maxLength={100}
              placeholder="e.g. mechanical, healthcare, driver"
              onChange={(e) => setCategory(e.target.value)}
            />
          </label>
        </div>
        <label className="block text-sm font-medium">
          Job description
          <textarea
            className="mt-1 w-full rounded border border-slate-300 px-2 py-1.5 font-normal"
            rows={8}
            maxLength={20000}
            placeholder="Paste the job description here"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
        </label>
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            className="rounded bg-slate-900 px-3 py-1.5 text-sm text-white disabled:opacity-50"
            disabled={!canDraft || draft.isPending}
            onClick={() => draft.mutate()}
          >
            {draft.isPending ? 'Drafting…' : 'Draft criteria from description'}
          </button>
          <label className="text-sm">
            <span className="mr-2">or start from a template</span>
            <select
              aria-label="Template"
              className="rounded border border-slate-300 px-2 py-1.5"
              value=""
              onChange={(e) => applyTemplate(e.target.value)}
            >
              <option value="">Choose…</option>
              {templates.data?.map((t) => (
                <option key={t.key} value={t.key}>
                  {t.title}
                </option>
              ))}
            </select>
          </label>
        </div>
        {!canDraft && (
          <p className="text-xs text-slate-500">
            Drafting needs a title and at least 20 characters of description.
          </p>
        )}
        {draft.isSuccess && (
          <Notice>
            {draft.data.from_cache ? 'Reused an earlier draft. ' : ''}
            The AI only proposes. Review and edit every criterion below before saving.
          </Notice>
        )}
        {draft.isError && (
          <Notice tone={draftError.code === 'daily_limit' ? 'warn' : 'error'}>
            {draft.error.message}
            {draftError.resume_at &&
              ` Available again around ${new Date(draftError.resume_at).toLocaleString()}.`}
          </Notice>
        )}
      </section>

      <section className="space-y-3">
        <h2 className="text-lg font-semibold">Criteria</h2>
        <CriteriaEditor items={items} onChange={setItems} warnings={warnings} />
      </section>

      {needsAck && (
        <Notice tone="warn">
          <label className="flex items-start gap-2">
            <input
              type="checkbox"
              checked={acknowledged}
              onChange={(e) => setAcknowledged(e.target.checked)}
            />
            <span>
              Some criteria refer to a protected attribute (age, gender, religion…). HireLens never
              scores on those. I understand, save anyway.
            </span>
          </label>
        </Notice>
      )}
      {save.isError && <Notice tone="error">{save.error.message}</Notice>}

      <button
        type="button"
        className="rounded bg-emerald-700 px-4 py-2 text-white disabled:opacity-50"
        disabled={title.trim().length < 2 || save.isPending || (warnings.length > 0 && !acknowledged)}
        onClick={() => save.mutate()}
      >
        {save.isPending ? 'Saving…' : 'Save job'}
      </button>
    </div>
  )
}
