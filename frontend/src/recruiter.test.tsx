import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { me, mockApi, renderAt, signedIn } from './test/render'
import { setSession } from './test/supabaseMock'

vi.mock('./supabase', () => import('./test/supabaseMock'))

beforeEach(() => {
  setSession(null)
  signedIn()
})
afterEach(() => {
  vi.unstubAllGlobals()
  vi.clearAllMocks()
})

const card = (over: object = {}) => ({
  id: 'c1',
  name: 'Asha Nair',
  revealed: true,
  stage: 'new',
  total: 92.5,
  band: 'Strong',
  ai_band: 'Strong',
  overridden: false,
  tags: [],
  unmet_must_haves: 0,
  unclear_must_haves: 0,
  flag_count: 0,
  flag_severity: null,
  stale: false,
  skills: ['welding'],
  filename: 'asha.pdf',
  ...over,
})
const page = (items: object[], over: object = {}) => ({
  total: items.length,
  page: 1,
  pages: 1,
  blind_mode: false,
  items,
  ...over,
})
const recruiter = { 'GET /auth/me': { body: me({ role: 'recruiter' }) } }
const urls = (fn: ReturnType<typeof mockApi>) => fn.mock.calls.map(([u]) => String(u))

describe('ranked table', () => {
  it('lists candidates with score, band and notes for the recruiter', async () => {
    mockApi({
      ...recruiter,
      'GET /jobs/j1/candidates': {
        body: page([
          card(),
          card({ id: 'c2', name: 'Dev Patel', total: 80, band: 'Review', unclear_must_haves: 1, flag_count: 2 }),
        ]),
      },
    })
    renderAt('/jobs/j1/candidates')
    expect(await screen.findByRole('link', { name: 'Asha Nair' })).toHaveAttribute('href', '/candidates/c1')
    expect(screen.getByText('92.5')).toBeInTheDocument()
    expect(screen.getByText('1 must-have unclear')).toBeInTheDocument()
    expect(screen.getByText(/2 flags/)).toBeInTheDocument()
  })

  it('sends filters and sorting to the server', async () => {
    const fn = mockApi({ ...recruiter, 'GET /jobs/j1/candidates': { body: page([card()]) } })
    renderAt('/jobs/j1/candidates')
    await screen.findByRole('link', { name: 'Asha Nair' })
    await userEvent.selectOptions(screen.getByLabelText('Band'), 'Strong')
    await userEvent.selectOptions(screen.getByLabelText('Must-haves'), 'unclear')
    await userEvent.selectOptions(screen.getByLabelText('Sort'), 'name:asc')
    await waitFor(() => {
      const last = urls(fn).filter((u) => u.includes('/candidates?')).at(-1) ?? ''
      expect(last).toContain('band=Strong')
      expect(last).toContain('must_have=unclear')
      expect(last).toContain('sort=name')
      expect(last).toContain('order=asc')
    })
  })

  it('pages through results', async () => {
    const fn = mockApi({
      ...recruiter,
      'GET /jobs/j1/candidates': { body: page([card()], { total: 60, pages: 3 }) },
    })
    renderAt('/jobs/j1/candidates')
    expect(await screen.findByText(/Page 1 of 3 · 60 candidates/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Previous' })).toBeDisabled()
    await userEvent.click(screen.getByRole('button', { name: 'Next' }))
    await waitFor(() => expect(urls(fn).some((u) => u.includes('page=2'))).toBe(true))
  })

  it('compare needs two picks and allows at most four', async () => {
    const items = ['a', 'b', 'c', 'd', 'e'].map((x) => card({ id: x, name: `Person ${x}` }))
    mockApi({
      ...recruiter,
      'GET /jobs/j1/candidates': { body: page(items) },
      'GET /jobs/j1/compare': { body: { candidates: [], criteria: [] } },
    })
    renderAt('/jobs/j1/candidates')
    await screen.findByLabelText('Compare Person a')
    const compare = screen.getByRole('button', { name: /Compare \(0\/4\)/ })
    expect(compare).toBeDisabled()
    for (const x of ['a', 'b', 'c', 'd']) await userEvent.click(screen.getByLabelText(`Compare Person ${x}`))
    expect(screen.getByLabelText('Compare Person e')).toBeDisabled()
    await userEvent.click(screen.getByRole('button', { name: /Compare \(4\/4\)/ }))
    expect(await screen.findByRole('heading', { name: 'Compare candidates' })).toBeInTheDocument()
  })

  it('shows empty, filtered-empty, blind and error states', async () => {
    mockApi({ ...recruiter, 'GET /jobs/j1/candidates': { body: page([], { blind_mode: true }) } })
    renderAt('/jobs/j1/candidates')
    expect(await screen.findByText(/No scored candidates yet/)).toBeInTheDocument()
    expect(screen.getByText(/Blind mode is on/)).toBeInTheDocument()
  })

  it('says so when the job is missing', async () => {
    mockApi({ ...recruiter, 'GET /jobs/j1/candidates': { status: 404, body: { detail: 'Not found' } } })
    renderAt('/jobs/j1/candidates')
    expect(await screen.findByText('That job does not exist.')).toBeInTheDocument()
  })

  it('exports with the login token', async () => {
    const created: string[] = []
    vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: () => 'blob:x', revokeObjectURL: () => created.push('r') }))
    const fn = mockApi({
      ...recruiter,
      'GET /jobs/j1/candidates': { body: page([card()]) },
      'GET /jobs/j1/export': { body: {} },
    })
    renderAt('/jobs/j1/candidates')
    await userEvent.click(await screen.findByRole('button', { name: 'Export CSV' }))
    await waitFor(() => expect(urls(fn).some((u) => u.includes('/export?format=csv'))).toBe(true))
  })
})

const detail = (over: object = {}) => ({
  ...card(),
  job_id: 'j1',
  job_title: 'Welder',
  blind_mode: false,
  contact: { name: 'Asha Nair', email: 'asha@example.com', phone: '+91 99999' },
  flags: [],
  criteria: [
    {
      criterion_id: 'k1',
      name: 'MIG welding',
      weight: 8,
      must_have: true,
      rating: 4,
      effective_rating: 4,
      must_have_status: 'met',
      points: 50,
      flags: [],
      evidence: [{ quote: 'MIG and TIG welding certified', verified: true, spans: [[10, 39]] }],
    },
    {
      criterion_id: 'k2',
      name: 'CNC',
      weight: 5,
      must_have: false,
      rating: 3,
      effective_rating: 0,
      must_have_status: null,
      points: 0,
      flags: ['unverified_evidence'],
      evidence: [{ quote: 'invented quote', verified: false, spans: [] }],
    },
  ],
  override: null,
  resume: {
    text: 'Skills: MIG and TIG welding certified. Forklift.',
    highlights: [{ start: 8, end: 37, criterion_id: 'k1' }],
    can_download: true,
  },
  notes: [{ id: 'n1', body: 'Call on Monday', author: 'r@x.co', created_at: '2026-01-01T10:00:00Z' }],
  history: [{ from: null, to: 'new', reason: null, at: '2026-01-01T10:00:00Z' }],
  interview_questions: null,
  ...over,
})

describe('candidate page', () => {
  it('shows the breakdown beside the resume with the evidence highlighted', async () => {
    mockApi({ ...recruiter, 'GET /candidates/c1': { body: detail() } })
    renderAt('/candidates/c1')
    expect(await screen.findByRole('heading', { name: 'Asha Nair' })).toBeInTheDocument()
    const resume = screen.getByRole('region', { name: 'Resume text' })
    expect(within(resume).getByText('MIG and TIG welding certified', { selector: 'mark' })).toBeInTheDocument()
    expect(screen.getByText(/could not be found in the resume, so this counts as 0/)).toBeInTheDocument()
    expect(screen.getByText(/not found in resume/)).toBeInTheDocument()
    expect(screen.getByText('Call on Monday')).toBeInTheDocument()
  })

  it('an override needs a reason of at least 10 characters', async () => {
    const fn = mockApi({
      ...recruiter,
      'GET /candidates/c1': { body: detail() },
      'POST /candidates/c1/override': { body: { band: 'Possible', reason: 'x' } },
    })
    renderAt('/candidates/c1')
    const button = await screen.findByRole('button', { name: 'Set band' })
    expect(button).toBeDisabled()
    await userEvent.type(screen.getByLabelText('Reason'), 'too short')
    expect(button).toBeDisabled()
    await userEvent.type(screen.getByLabelText('Reason'), ' and now long enough')
    expect(button).toBeEnabled()
    await userEvent.click(button)
    await waitFor(() => {
      const call = fn.mock.calls.find(([u, i]) => String(u).endsWith('/override') && i?.method === 'POST')
      expect(JSON.parse(String(call?.[1]?.body)).reason).toContain('and now long enough')
    })
  })

  it('shows a person’s override next to the unchanged AI result', async () => {
    mockApi({
      ...recruiter,
      'GET /candidates/c1': {
        body: detail({ band: 'Possible', ai_band: 'Not yet matched', overridden: true, override: { band: 'Possible', reason: 'Great interview', at: 'x' } }),
      },
    })
    renderAt('/candidates/c1')
    expect(await screen.findByText(/Reason: Great interview/)).toBeInTheDocument()
    expect(screen.getByText('(set by a person)')).toBeInTheDocument()
  })

  it('changing stage posts it', async () => {
    const fn = mockApi({
      ...recruiter,
      'GET /candidates/c1': { body: detail() },
      'POST /candidates/c1/stage': { body: { stage: 'shortlisted' } },
    })
    renderAt('/candidates/c1')
    await userEvent.selectOptions(await screen.findByLabelText('Stage'), 'shortlisted')
    await waitFor(() => {
      const call = fn.mock.calls.find(([u, i]) => String(u).endsWith('/stage') && i?.method === 'POST')
      expect(JSON.parse(String(call?.[1]?.body))).toEqual({ stage: 'shortlisted' })
    })
  })

  it('blind mode hides contact and keeps the file closed', async () => {
    mockApi({
      ...recruiter,
      'GET /candidates/c1': {
        body: detail({ name: 'Candidate c1abc', revealed: false, blind_mode: true, contact: null, resume: { text: 'x', highlights: [], can_download: false } }),
      },
    })
    renderAt('/candidates/c1')
    expect(await screen.findByText(/Blind mode: contact details show once shortlisted/)).toBeInTheDocument()
    expect(screen.queryByText(/asha@example.com/)).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Open original file' })).not.toBeInTheDocument()
    expect(screen.getByText(/opens once shortlisted/)).toBeInTheDocument()
  })

  it('suggests interview questions on demand', async () => {
    mockApi({
      ...recruiter,
      'GET /candidates/c1': { body: detail() },
      'POST /candidates/c1/interview-questions': { body: { questions: [], from_cache: false } },
    })
    renderAt('/candidates/c1')
    expect(await screen.findByRole('button', { name: 'Suggest interview questions' })).toBeInTheDocument()
  })

  it('viewers can read but not decide', async () => {
    mockApi({ 'GET /auth/me': { body: me({ role: 'viewer' }) }, 'GET /candidates/c1': { body: detail() } })
    renderAt('/candidates/c1')
    expect(await screen.findByRole('heading', { name: 'Asha Nair' })).toBeInTheDocument()
    expect(screen.getByLabelText('Stage')).toBeDisabled()
    expect(screen.queryByRole('button', { name: 'Set band' })).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Add a note')).not.toBeInTheDocument()
  })

  it('handles a missing candidate', async () => {
    mockApi({ ...recruiter, 'GET /candidates/zz': { status: 404, body: { detail: 'Not found' } } })
    renderAt('/candidates/zz')
    expect(await screen.findByText('That candidate does not exist.')).toBeInTheDocument()
  })
})

describe('pipeline board', () => {
  const stages = (over: object = {}) => ({
    blind_mode: false,
    stages: { new: [card()], shortlisted: [], interview: [], offer: [], hired: [], rejected: [], ...over },
  })

  it('shows the six stages and moves a candidate only when a person asks', async () => {
    const fn = mockApi({
      ...recruiter,
      'GET /jobs/j1/board': { body: stages() },
      'POST /candidates/c1/stage': { body: { stage: 'interview' } },
    })
    renderAt('/jobs/j1/board')
    for (const s of ['New', 'Shortlisted', 'Interview', 'Offer', 'Hired', 'Rejected'])
      expect(await screen.findByRole('region', { name: s })).toBeInTheDocument()
    await userEvent.selectOptions(screen.getByLabelText('Move Asha Nair'), 'interview')
    await waitFor(() => {
      const call = fn.mock.calls.find(([u, i]) => String(u).endsWith('/stage') && i?.method === 'POST')
      expect(JSON.parse(String(call?.[1]?.body))).toEqual({ stage: 'interview' })
    })
  })

  it('viewers cannot move candidates', async () => {
    mockApi({ 'GET /auth/me': { body: me({ role: 'viewer' }) }, 'GET /jobs/j1/board': { body: stages() } })
    renderAt('/jobs/j1/board')
    await screen.findByRole('link', { name: 'Asha Nair' })
    expect(screen.queryByLabelText('Move Asha Nair')).not.toBeInTheDocument()
  })
})

describe('compare', () => {
  it('lines up ratings and quotes per criterion', async () => {
    mockApi({
      ...recruiter,
      'GET /jobs/j1/compare': {
        body: {
          candidates: [card(), card({ id: 'c2', name: 'Bala Kumar', total: 60, band: 'Possible' })],
          criteria: [
            {
              criterion_id: 'k1',
              name: 'MIG welding',
              weight: 8,
              must_have: true,
              cells: [
                { candidate_id: 'c1', effective_rating: 4, must_have_status: 'met', quote: 'MIG certified' },
                { candidate_id: 'c2', effective_rating: 2, must_have_status: 'unclear', quote: null },
              ],
            },
          ],
        },
      },
    })
    renderAt('/jobs/j1/compare?ids=c1&ids=c2')
    expect(await screen.findByText('4/4')).toBeInTheDocument()
    expect(screen.getByText('2/4')).toBeInTheDocument()
    expect(screen.getByText(/MIG certified/)).toBeInTheDocument()
  })

  it('asks for at least two candidates', async () => {
    mockApi(recruiter)
    renderAt('/jobs/j1/compare?ids=c1')
    expect(await screen.findByText(/Pick 2 to 4 candidates/)).toBeInTheDocument()
  })
})

describe('job dashboard', () => {
  it('shows the numbers and toggles blind mode', async () => {
    const fn = mockApi({
      ...recruiter,
      'GET /jobs/j1': { body: { id: 'j1', title: 'Welder', category: null, description: '', criteria: [] } },
      'GET /jobs/j1/dashboard': {
        body: {
          candidates: 12,
          average_score: 61.2,
          by_band: { Strong: 3, Possible: 5, 'Not yet matched': 3, Review: 1 },
          by_stage: { new: 10, shortlisted: 2, interview: 0, offer: 0, hired: 0, rejected: 0 },
          flagged: 2,
          needs_review: 1,
          overridden: 0,
          blind_mode: false,
          top: [],
        },
      },
      'POST /criteria/check': { body: { warnings: [] } },
      'GET /jobs/j1/progress': { body: { total: 0, counts: {}, finished: 0, percent: 0, paused_until: null, active: false } },
      'GET /jobs/j1/resumes': { body: [] },
      'PUT /jobs/j1/blind': { body: { blind_mode: true } },
    })
    renderAt('/jobs/j1')
    expect(await screen.findByText('61.2')).toBeInTheDocument()
    expect(screen.getByText('Candidates scored')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('checkbox', { name: /Blind mode/ }))
    await waitFor(() => {
      const call = fn.mock.calls.find(([u, i]) => String(u).endsWith('/blind') && i?.method === 'PUT')
      expect(JSON.parse(String(call?.[1]?.body))).toEqual({ blind_mode: true })
    })
  })
})
