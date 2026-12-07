import { useQuery, useQueryClient } from '@tanstack/react-query'
import type { Session } from '@supabase/supabase-js'
import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'

import { ApiError, apiFetch } from '../api'
import { supabase } from '../supabase'

export type Me = {
  registered: boolean
  user_id: string | null
  org_id: string | null
  org_name: string | null
  role: 'admin' | 'recruiter' | 'viewer' | null
  email: string | null
  is_demo: boolean
  can_create_org: boolean
}

type AuthValue = {
  session: Session | null
  loading: boolean
  signOut: () => Promise<void>
}

const AuthContext = createContext<AuthValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null)
  const [loading, setLoading] = useState(true)
  const queryClient = useQueryClient()

  useEffect(() => {
    let active = true
    supabase.auth.getSession().then(({ data }) => {
      if (active) {
        setSession(data.session)
        setLoading(false)
      }
    })
    const { data } = supabase.auth.onAuthStateChange((_event, next) => setSession(next))
    return () => {
      active = false
      data.subscription.unsubscribe()
    }
  }, [])

  const value = useMemo<AuthValue>(
    () => ({
      session,
      loading,
      signOut: async () => {
        await supabase.auth.signOut()
        queryClient.clear()
      },
    }),
    [session, loading, queryClient],
  )
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): AuthValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}

/** Who the API says we are. Retries while a sleeping free-tier server wakes up. */
export function useMe() {
  const { session } = useAuth()
  return useQuery({
    queryKey: ['me', session?.user.id],
    queryFn: () => apiFetch<Me>('/auth/me'),
    enabled: Boolean(session),
    retry: (count, error) =>
      import.meta.env.MODE !== 'test' &&
      !(error instanceof ApiError && error.status < 500) &&
      count < 6,
    retryDelay: (n) => Math.min(2000 * 2 ** n, 15000),
  })
}
