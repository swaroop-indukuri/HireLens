import { vi } from 'vitest'

type S = { access_token: string; user: { id: string } } | null
let session: S = null
const listeners = new Set<(event: string, s: S) => void>()

export const authConfigured = true

export function setSession(s: S) {
  session = s
  listeners.forEach((l) => l('TEST', s))
}

export const supabase = {
  auth: {
    getSession: vi.fn(async () => ({ data: { session } })),
    onAuthStateChange: vi.fn((cb: (event: string, s: S) => void) => {
      listeners.add(cb)
      return { data: { subscription: { unsubscribe: () => listeners.delete(cb) } } }
    }),
    signInWithPassword: vi.fn<(creds: { email: string; password: string }) => Promise<{ error: unknown }>>(
      async () => ({ error: null }),
    ),
    signUp: vi.fn<(args: unknown) => Promise<{ data: { session: null }; error: unknown }>>(
      async () => ({ data: { session: null }, error: null }),
    ),
    signOut: vi.fn(async () => {
      setSession(null)
      return { error: null }
    }),
  },
}
