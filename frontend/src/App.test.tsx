import { screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { setSession } from './test/supabaseMock'
import { mockApi, renderAt } from './test/render'

vi.mock('./supabase', () => import('./test/supabaseMock'))

beforeEach(() => setSession(null))
afterEach(() => vi.unstubAllGlobals())

describe('routing', () => {
  it('renders home with nav', () => {
    renderAt('/')
    expect(screen.getByText('Welcome to HireLens')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Status' })).toBeInTheDocument()
  })

  it('renders not found', () => {
    renderAt('/nope')
    expect(screen.getByText('Page not found')).toBeInTheDocument()
  })
})

describe('status page', () => {
  it('shows healthy', async () => {
    mockApi({ 'GET /health': { body: { status: 'ok', database: 'ok', version: '0.1.0' } } })
    renderAt('/status')
    expect(await screen.findByText('API healthy')).toBeInTheDocument()
  })

  it('shows degraded when database is down', async () => {
    mockApi({
      'GET /health': { status: 503, body: { status: 'degraded', database: 'error', version: '0.1.0' } },
    })
    renderAt('/status')
    expect(await screen.findByText('API degraded')).toBeInTheDocument()
  })

  it('shows unreachable on network failure', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('network')))
    renderAt('/status')
    expect(await screen.findByText('API unreachable')).toBeInTheDocument()
  })
})
