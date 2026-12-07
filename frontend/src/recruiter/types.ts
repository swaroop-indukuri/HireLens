export const STAGES = ['new', 'shortlisted', 'interview', 'offer', 'hired', 'rejected'] as const
export type Stage = (typeof STAGES)[number]
export const STAGE_LABEL: Record<Stage, string> = {
  new: 'New',
  shortlisted: 'Shortlisted',
  interview: 'Interview',
  offer: 'Offer',
  hired: 'Hired',
  rejected: 'Rejected',
}
export const BANDS = ['Strong', 'Possible', 'Not yet matched', 'Review'] as const

export type Card = {
  id: string
  name: string
  revealed: boolean
  stage: Stage
  total: number | null
  band: string | null
  ai_band: string | null
  overridden: boolean
  tags: string[]
  unmet_must_haves: number
  unclear_must_haves: number
  flag_count: number
  flag_severity: string | null
  stale: boolean
  skills: string[]
  filename: string | null
}

export type Page = {
  total: number
  page: number
  pages: number
  blind_mode: boolean
  items: Card[]
}

export type Evidence = { quote: string; verified: boolean; spans: [number, number][] }
export type Breakdown = {
  criterion_id: string
  name: string
  weight: number
  must_have: boolean
  rating: number | null
  effective_rating: number | null
  must_have_status: string | null
  points: number | null
  flags: string[]
  evidence: Evidence[]
}
export type Flag = { kind: string; severity: string; detail: string }
export type Detail = Card & {
  job_id: string
  job_title: string
  blind_mode: boolean
  contact: { name?: string; email?: string; phone?: string } | null
  flags: Flag[]
  criteria: Breakdown[]
  override: { band: string; reason: string; at: string } | null
  resume: {
    text: string
    highlights: { start: number; end: number; criterion_id: string }[]
    can_download: boolean
  }
  notes: { id: string; body: string; author: string | null; created_at: string }[]
  history: { from: string | null; to: string; reason: string | null; at: string }[]
  interview_questions: { topic: string; question: string; why: string }[] | null
}

export const bandClass = (band: string | null) =>
  band === 'Strong'
    ? 'bg-emerald-100 text-emerald-900'
    : band === 'Possible'
      ? 'bg-sky-100 text-sky-900'
      : band === 'Review'
        ? 'bg-amber-100 text-amber-900'
        : 'bg-slate-100 text-slate-700'
