export const CRITERION_TYPES = [
  'skill',
  'experience',
  'education',
  'licence',
  'language',
  'other',
] as const
export type CriterionType = (typeof CRITERION_TYPES)[number]

/** A criterion while it is being edited. `id` exists only for already-saved criteria. */
export type CriterionDraft = {
  key: string
  id?: string
  name: string
  type: CriterionType
  must_have: boolean
  weight: number
  description: string
}

export type ApiCriterion = Omit<CriterionDraft, 'key'>

export type Warning = { index: number; attribute: string; matched: string; message: string }

export type Template = {
  key: string
  title: string
  category: string
  description: string
  criteria: ApiCriterion[]
}

let counter = 0
export const newKey = () => `c${++counter}`

export const toDrafts = (items: ApiCriterion[]): CriterionDraft[] =>
  items.map((c) => ({ ...c, key: newKey() }))

export const blankCriterion = (): CriterionDraft => ({
  key: newKey(),
  name: '',
  type: 'skill',
  must_have: false,
  weight: 5,
  description: '',
})

export const toPayload = (items: CriterionDraft[]): ApiCriterion[] =>
  items.map((c) => ({
    id: c.id,
    name: c.name,
    type: c.type,
    must_have: c.must_have,
    weight: c.weight,
    description: c.description,
  }))
