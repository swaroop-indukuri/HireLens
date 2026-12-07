import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { setSession, supabase } from './test/supabaseMock'
import { me, mockApi, renderAt, signedIn } from './test/render'

vi.mock('./supabase', () => import('./test/supabaseMock'))

beforeEach(() => setSession(null))
afterEach(() => {
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
  vi.clearAllMocks()
})

describe('signed out', () => {
  it('redirects a protected page to sign in', async () => {
    renderAt('/jobs')
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument()
  })

  it('signs in with email and password', async () => {
    renderAt('/login')
    await userEvent.type(screen.getByLabelText('Email'), 'a@b.co')
    await userEvent.type(screen.getByLabelText('Password'), 'secret123')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(supabase.auth.signInWithPassword).toHaveBeenCalledWith({
      email: 'a@b.co',
      password: 'secret123',
    })
  })

  it('shows sign-in errors from Supabase', async () => {
    supabase.auth.signInWithPassword.mockResolvedValueOnce({
      error: { message: 'Invalid login credentials' },
    })
    renderAt('/login')
    await userEvent.type(screen.getByLabelText('Email'), 'a@b.co')
    await userEvent.type(screen.getByLabelText('Password'), 'wrongwrong')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('Invalid login credentials')).toBeInTheDocument()
  })

  it('Try demo signs in as the shared demo user', async () => {
    vi.stubEnv('VITE_DEMO_EMAIL', 'demo@example.com')
    vi.stubEnv('VITE_DEMO_PASSWORD', 'demo-pass')
    renderAt('/login')
    await userEvent.click(screen.getByRole('button', { name: 'Try demo' }))
    expect(supabase.auth.signInWithPassword).toHaveBeenCalledWith({
      email: 'demo@example.com',
      password: 'demo-pass',
    })
  })

  it('Try demo explains when the demo is not configured', async () => {
    vi.stubEnv('VITE_DEMO_EMAIL', '')
    vi.stubEnv('VITE_DEMO_PASSWORD', '')
    renderAt('/login')
    await userEvent.click(screen.getByRole('button', { name: 'Try demo' }))
    expect(await screen.findByText('The demo is not set up yet.')).toBeInTheDocument()
    expect(supabase.auth.signInWithPassword).not.toHaveBeenCalled()
  })

  it('sign-up asks the user to confirm their email', async () => {
    renderAt('/signup')
    await userEvent.type(screen.getByLabelText('Email'), 'new@b.co')
    await userEvent.type(screen.getByLabelText(/Password/), 'longenough1')
    await userEvent.click(screen.getByRole('button', { name: 'Create account' }))
    expect(await screen.findByText(/confirmation link/)).toBeInTheDocument()
  })
})

describe('signed in', () => {
  it('first sign-up creates the organisation through the API', async () => {
    signedIn()
    const api = mockApi({
      'GET /auth/me': { body: me({ registered: false, org_name: null, role: null, can_create_org: true }) },
      'POST /auth/bootstrap': { status: 201, body: me() },
      'GET /jobs': { body: [] },
    })
    renderAt('/onboarding')
    await userEvent.type(await screen.findByLabelText('Organisation name'), 'Acme Hiring')
    await userEvent.click(screen.getByRole('button', { name: 'Create organisation' }))
    await waitFor(() => {
      const call = api.mock.calls.find(([u]) => String(u).endsWith('/auth/bootstrap'))
      expect(call).toBeTruthy()
      expect(JSON.parse(String(call![1]!.body))).toEqual({ org_name: 'Acme Hiring' })
      expect(new Headers(call![1]!.headers).get('Authorization')).toBe('Bearer tok')
    })
  })

  it('later sign-ups are told to ask for an invite', async () => {
    signedIn()
    mockApi({ 'GET /auth/me': { body: me({ registered: false, role: null, can_create_org: false }) } })
    renderAt('/onboarding')
    expect(await screen.findByText('Ask your admin for an invite')).toBeInTheDocument()
  })

  it('an unregistered user is sent to onboarding from a protected page', async () => {
    signedIn()
    mockApi({ 'GET /auth/me': { body: me({ registered: false, role: null, can_create_org: true }) } })
    renderAt('/jobs')
    expect(await screen.findByText('Set up your organisation')).toBeInTheDocument()
  })

  it('shows the jobs list with the org and role in the header', async () => {
    signedIn()
    const api = mockApi({
      'GET /auth/me': { body: me() },
      'GET /jobs': { body: [{ id: 'j1', title: 'Staff Nurse', category: 'Healthcare', status: 'open' }] },
    })
    renderAt('/jobs')
    expect(await screen.findByText('Staff Nurse')).toBeInTheDocument()
    expect(screen.getByText(/Acme · admin/)).toBeInTheDocument()
    expect(new Headers(api.mock.calls[0][1]!.headers).get('Authorization')).toBe('Bearer tok')
  })

  it('demo users see a read-only banner', async () => {
    signedIn()
    mockApi({ 'GET /auth/me': { body: me({ is_demo: true, role: 'viewer' }) }, 'GET /jobs': { body: [] } })
    renderAt('/jobs')
    expect(await screen.findByText(/demo organisation. It is read-only/)).toBeInTheDocument()
  })

  it('shows an error with a retry when the server cannot be reached', async () => {
    signedIn()
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('network down')))
    renderAt('/jobs')
    expect(await screen.findByText(/Could not reach the server/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })

  it('signing out clears the session', async () => {
    signedIn()
    mockApi({ 'GET /auth/me': { body: me() }, 'GET /jobs': { body: [] } })
    renderAt('/jobs')
    await userEvent.click(await screen.findByRole('button', { name: 'Sign out' }))
    expect(supabase.auth.signOut).toHaveBeenCalled()
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument()
  })
})
