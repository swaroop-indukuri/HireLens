import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { vi } from 'vitest'

import App from '../App'
import { AuthProvider } from '../auth/AuthContext'
import { setSession } from './supabaseMock'

export function renderAt(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <AuthProvider>
        <MemoryRouter initialEntries={[path]}>
          <App />
        </MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>,
  )
}

export const signedIn = () => setSession({ access_token: 'tok', user: { id: 'u1' } })

export type Routes = Record<string, { status?: number; body: unknown }>

/** Stub fetch: keys are "METHOD /path". Unlisted calls fail the test loudly. */
export function mockApi(routes: Routes) {
  const fn = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input))
    const key = `${init?.method ?? 'GET'} ${url.pathname}`
    const hit = routes[key]
    if (!hit) throw new Error(`Unexpected request: ${key}`)
    const status = hit.status ?? 200
    return { ok: status < 400, status, json: async () => hit.body } as Response
  })
  vi.stubGlobal('fetch', fn)
  return fn
}

export const me = (over: object = {}) => ({
  registered: true,
  user_id: 'u1',
  org_id: 'o1',
  org_name: 'Acme',
  role: 'admin',
  email: 'a@b.co',
  is_demo: false,
  can_create_org: false,
  ...over,
})
