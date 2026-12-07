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
