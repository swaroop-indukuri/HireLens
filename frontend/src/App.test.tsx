import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'

import App from './App'

function renderAt(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

function mockHealth(status: number, body: object) {
  vi.stubGlobal(
    'fetch',
    vi.fn().mockResolvedValue({ ok: status < 400, status, json: async () => body }),
  )
}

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
    mockHealth(200, { status: 'ok', database: 'ok', version: '0.1.0' })
    renderAt('/status')
    expect(await screen.findByText('API healthy')).toBeInTheDocument()
  })

  it('shows degraded when database is down', async () => {
    mockHealth(503, { status: 'degraded', database: 'error', version: '0.1.0' })
    renderAt('/status')
    expect(await screen.findByText('API degraded')).toBeInTheDocument()
  })

  it('shows unreachable on network failure', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new Error('network')))
    renderAt('/status')
    expect(await screen.findByText('API unreachable')).toBeInTheDocument()
  })
})
