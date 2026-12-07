import { fireEvent, screen, waitFor } from '@testing-library/react'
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

const DESC = 'We need a CNC technician. Must have MIG or TIG welding certification.'
const drafted = [
  { name: 'MIG/TIG welding', type: 'skill', must_have: true, weight: 8, description: 'Certified' },
  { name: 'CNC maintenance', type: 'experience', must_have: false, weight: 5, description: '' },
]
const saved = {
  id: 'j1',
  title: 'Mechanical Technician',
  category: 'mechanical',
  description: DESC,
  status: 'open',
  blind_mode: false,
  created_at: '2026-01-01T00:00:00Z',
  criteria: drafted.map((c, i) => ({ ...c, id: `c${i}`, position: i })),
}
const templates = [
  {
    key: 'staff_nurse',
    title: 'Staff Nurse',
    category: 'healthcare',
    description: 'Ward care',
    criteria: [
      { name: 'Nursing registration', type: 'licence', must_have: true, weight: 9, description: '' },
    ],
  },
]

const bodyOf = (fn: ReturnType<typeof mockApi>, key: string) => {
  const call = fn.mock.calls.find(
    ([url, init]) => `${init?.method ?? 'GET'} ${new URL(String(url)).pathname}` === key,
  )
  return call && JSON.parse(String(call[1]?.body))
}

describe('jobs list', () => {
  it('shows criteria counts and a New job button for recruiters', async () => {
    mockApi({
      'GET /auth/me': { body: me({ role: 'recruiter' }) },
      'GET /jobs': {
        body: [{ id: 'j1', title: 'Welder', category: 'mechanical', status: 'open', criteria_count: 4 }],
      },
    })
    renderAt('/jobs')
    expect(await screen.findByText(/4 criteria/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'New job' })).toBeInTheDocument()
  })

  it('hides New job from viewers', async () => {
    mockApi({ 'GET /auth/me': { body: me({ role: 'viewer' }) }, 'GET /jobs': { body: [] } })
    renderAt('/jobs')
    expect(await screen.findByText(/No jobs yet/)).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'New job' })).not.toBeInTheDocument()
  })
})

describe('new job', () => {
  const routes = () => ({
    'GET /auth/me': { body: me({ role: 'recruiter' }) },
    'GET /templates': { body: templates },
    'POST /criteria/check': { body: { warnings: [] } },
  })

  it('drafts criteria from a pasted description, lets me change a weight, and saves', async () => {
    const fn = mockApi({
      ...routes(),
      'POST /jobs/draft-criteria': { body: { criteria: drafted, warnings: [], from_cache: false } },
      'POST /jobs': { status: 201, body: saved },
      'GET /jobs/j1': { body: saved },
      'GET /jobs': { body: [] },
    })
    renderAt('/jobs/new')
    await userEvent.type(await screen.findByLabelText('Job title'), 'Mechanical Technician')
    await userEvent.type(screen.getByLabelText('Category'), 'mechanical')
    fireEvent.change(screen.getByLabelText('Job description'), { target: { value: DESC } })
    await userEvent.click(screen.getByRole('button', { name: /Draft criteria/ }))

    expect(await screen.findByDisplayValue('MIG/TIG welding')).toBeInTheDocument()
    expect(screen.getByText(/The AI only proposes/)).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText('Criterion 2 weight'), { target: { value: '9' } })
    await userEvent.click(screen.getByRole('button', { name: 'Save job' }))

    await waitFor(() => expect(bodyOf(fn, 'POST /jobs')).toBeTruthy())
    const sent = bodyOf(fn, 'POST /jobs')
    expect(sent.title).toBe('Mechanical Technician')
    expect(sent.criteria.map((c: { weight: number }) => c.weight)).toEqual([8, 9])
    expect(sent.criteria[0].must_have).toBe(true)
    expect(await screen.findByRole('heading', { name: 'Mechanical Technician' })).toBeInTheDocument()
  })

  it('a template fills the editor', async () => {
    mockApi(routes())
    renderAt('/jobs/new')
    await screen.findByLabelText('Template')
    await waitFor(() => expect(screen.getByRole('option', { name: 'Staff Nurse' })).toBeInTheDocument())
    await userEvent.selectOptions(screen.getByLabelText('Template'), 'staff_nurse')
    expect(await screen.findByDisplayValue('Nursing registration')).toBeInTheDocument()
    expect(screen.getByLabelText('Job title')).toHaveValue('Staff Nurse')
  })

  it('Draft is disabled until there is a title and a real description', async () => {
    mockApi(routes())
    renderAt('/jobs/new')
    expect(await screen.findByRole('button', { name: /Draft criteria/ })).toBeDisabled()
  })

  it('explains a daily AI limit and tells me when it resets', async () => {
    mockApi({
      ...routes(),
      'POST /jobs/draft-criteria': {
        status: 429,
        body: {
          detail: {
            code: 'daily_limit',
            message: 'The daily AI limit is reached.',
            resume_at: '2026-12-08T08:00:00+00:00',
          },
        },
      },
    })
    renderAt('/jobs/new')
    await userEvent.type(await screen.findByLabelText('Job title'), 'Welder')
    fireEvent.change(screen.getByLabelText('Job description'), { target: { value: DESC } })
    await userEvent.click(screen.getByRole('button', { name: /Draft criteria/ }))
    expect(await screen.findByText(/daily AI limit is reached/)).toBeInTheDocument()
    expect(screen.getByText(/Available again around/)).toBeInTheDocument()
  })

  it('warns about a protected attribute and blocks saving until acknowledged', async () => {
    const fn = mockApi({
      ...routes(),
      'POST /criteria/check': {
        body: {
          warnings: [
            { index: 0, attribute: 'age', matched: 'under 30', message: '"under 30" looks like a reference to age.' },
          ],
        },
      },
      'POST /jobs': { status: 201, body: saved },
      'GET /jobs/j1': { body: saved },
      'GET /jobs': { body: [] },
    })
    renderAt('/jobs/new')
    await userEvent.type(await screen.findByLabelText('Job title'), 'Driver')
    await userEvent.click(screen.getByRole('button', { name: '+ Add criterion' }))
    await userEvent.type(screen.getByLabelText('Criterion 1 name'), 'Must be under 30')

    expect(await screen.findByText(/looks like a reference to age/)).toBeInTheDocument()
    const save = screen.getByRole('button', { name: 'Save job' })
    expect(save).toBeDisabled()
    await userEvent.click(screen.getByLabelText(/I understand, save anyway/))
    expect(save).toBeEnabled()
    await userEvent.click(save)
    await waitFor(() => expect(bodyOf(fn, 'POST /jobs')?.acknowledge_protected).toBe(true))
  })
})

describe('job page', () => {
  it('changing a weight saves the whole list with the original ids', async () => {
    const fn = mockApi({
      'GET /auth/me': { body: me({ role: 'recruiter' }) },
      'GET /jobs/j1': { body: saved },
      'GET /jobs': { body: [] },
      'POST /criteria/check': { body: { warnings: [] } },
      'PUT /jobs/j1/criteria': { body: saved.criteria },
    })
    renderAt('/jobs/j1')
    await screen.findByDisplayValue('CNC maintenance')
    expect(screen.getByRole('button', { name: 'Save criteria' })).toBeDisabled()
    fireEvent.change(screen.getByLabelText('Criterion 1 weight'), { target: { value: '3' } })
    await userEvent.click(screen.getByRole('button', { name: 'Save criteria' }))
    await waitFor(() => expect(bodyOf(fn, 'PUT /jobs/j1/criteria')).toBeTruthy())
    const sent = bodyOf(fn, 'PUT /jobs/j1/criteria')
    expect(sent.criteria.map((c: { id: string; weight: number }) => [c.id, c.weight])).toEqual([
      ['c0', 3],
      ['c1', 5],
    ])
  })

  it('is read-only for viewers', async () => {
    mockApi({
      'GET /auth/me': { body: me({ role: 'viewer' }) },
      'GET /jobs/j1': { body: saved },
      'POST /criteria/check': { body: { warnings: [] } },
    })
    renderAt('/jobs/j1')
    expect(await screen.findByDisplayValue('CNC maintenance')).toBeDisabled()
    expect(screen.queryByRole('button', { name: 'Save criteria' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: '+ Add criterion' })).not.toBeInTheDocument()
  })

  it('says so when the job does not exist', async () => {
    mockApi({
      'GET /auth/me': { body: me() },
      'GET /jobs/nope': { status: 404, body: { detail: 'Not found' } },
    })
    renderAt('/jobs/nope')
    expect(await screen.findByText('That job does not exist.')).toBeInTheDocument()
  })
})

describe('resume upload and progress', () => {
  const progress = (over: object = {}) => ({
    total: 4,
    counts: { queued: 1, running: 1, done: 2, failed: 0, needs_attention: 0, paused: 0 },
    finished: 2,
    percent: 50,
    paused_until: null,
    active: false,
    ...over,
  })
  const base = (extra: object = {}) => ({
    'GET /auth/me': { body: me({ role: 'recruiter' }) },
    'GET /jobs/j1': { body: saved },
    'POST /criteria/check': { body: { warnings: [] } },
    'GET /jobs/j1/resumes': {
      body: [
        { id: 'r1', filename: 'a.pdf', status: 'done', error: null },
        { id: 'r2', filename: 'scan.pdf', status: 'needs_attention', error: 'Looks like a scan' },
      ],
    },
    ...extra,
  })

  it('shows a progress bar and per-file status', async () => {
    mockApi(base({ 'GET /jobs/j1/progress': { body: progress() } }))
    renderAt('/jobs/j1')
    const bar = await screen.findByRole('progressbar', { name: 'Processing progress' })
    expect(bar).toHaveAttribute('aria-valuenow', '50')
    expect(screen.getByText('2 of 4 processed')).toBeInTheDocument()
    expect(screen.getByText('Looks like a scan')).toBeInTheDocument()
  })

  it('explains a daily-limit pause and when it resumes', async () => {
    mockApi(
      base({
        'GET /jobs/j1/progress': {
          body: progress({
            counts: { queued: 0, running: 0, done: 2, failed: 0, needs_attention: 0, paused: 2 },
            paused_until: '2026-12-08T08:00:00+00:00',
            active: true,
          }),
        },
      }),
    )
    renderAt('/jobs/j1')
    expect(await screen.findByText(/daily AI limit was reached/)).toBeInTheDocument()
    expect(screen.getByText(/Nothing is lost/)).toBeInTheDocument()
  })

  it('uploads the chosen files as multipart and reports rejections', async () => {
    const fn = mockApi(
      base({
        'GET /jobs/j1/progress': { body: progress({ total: 0, finished: 0, percent: 0, counts: {} }) },
        'POST /jobs/j1/resumes': {
          status: 201,
          body: {
            accepted: 1,
            duplicates: ['dup.pdf'],
            rejected: [{ name: 'notes.txt', reason: 'only PDF, DOCX and ZIP files are accepted' }],
          },
        },
      }),
    )
    renderAt('/jobs/j1')
    const input = await screen.findByLabelText(/Upload PDF, DOCX or ZIP/)
    const file = new File(['%PDF-1.4'], 'cv.pdf', { type: 'application/pdf' })
    await userEvent.upload(input, file)
    expect(await screen.findByText(/1 queued · 1 duplicate skipped · 1 rejected/)).toBeInTheDocument()
    expect(screen.getByText(/notes.txt: only PDF/)).toBeInTheDocument()
    const call = fn.mock.calls.find(([u, i]) => String(u).endsWith('/jobs/j1/resumes') && i?.method === 'POST')
    expect(call?.[1]?.body).toBeInstanceOf(FormData)
    expect(new Headers(call?.[1]?.headers).get('Content-Type')).toBeNull()
  })

  it('retry sends the request for a needs-attention file', async () => {
    const fn = mockApi(
      base({
        'GET /jobs/j1/progress': { body: progress() },
        'POST /resumes/r2/retry': { status: 202, body: { status: 'queued' } },
      }),
    )
    renderAt('/jobs/j1')
    await userEvent.click(await screen.findByRole('button', { name: /Retry/ }))
    await waitFor(() =>
      expect(fn.mock.calls.some(([u, i]) => String(u).endsWith('/resumes/r2/retry') && i?.method === 'POST')).toBe(true),
    )
  })

  it('viewers see progress but cannot upload', async () => {
    mockApi(
      base({
        'GET /auth/me': { body: me({ role: 'viewer' }) },
        'GET /jobs/j1/progress': { body: progress() },
      }),
    )
    renderAt('/jobs/j1')
    await screen.findByRole('progressbar')
    expect(screen.queryByLabelText(/Upload PDF/)).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Retry/ })).not.toBeInTheDocument()
  })

  it('blocks uploading until the job has criteria', async () => {
    mockApi(
      base({
        'GET /jobs/j1': { body: { ...saved, criteria: [] } },
        'GET /jobs/j1/progress': { body: progress({ total: 0, finished: 0, percent: 0, counts: {} }) },
      }),
    )
    renderAt('/jobs/j1')
    expect(await screen.findByText(/Save at least one criterion above/)).toBeInTheDocument()
    expect(screen.getByLabelText(/Upload PDF/)).toBeDisabled()
  })
})
