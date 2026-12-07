import { Navigate, Outlet, useLocation } from 'react-router-dom'

import Notice, { WakingUp } from '../components/Notice'
import { useAuth, useMe } from './AuthContext'

/** Gate: signed in, and attached to an organisation. */
export default function RequireAuth() {
  const { session, loading } = useAuth()
  const me = useMe()
  const location = useLocation()

  if (loading) return <p className="text-slate-600">Loading…</p>
  if (!session) return <Navigate to="/login" replace state={{ from: location.pathname }} />
  if (me.isPending) return <WakingUp />
  if (me.isError) {
    return (
      <div className="space-y-3">
        <Notice tone="error">Could not reach the server. {me.error.message}</Notice>
        <button className="rounded-md bg-slate-900 px-4 py-2 text-sm text-white" onClick={() => me.refetch()}>
          Try again
        </button>
      </div>
    )
  }
  if (!me.data.registered) return <Navigate to="/onboarding" replace />
  return <Outlet />
}
