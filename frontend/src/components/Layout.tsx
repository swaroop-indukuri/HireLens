import { NavLink, Outlet } from 'react-router-dom'

import { useAuth, useMe } from '../auth/AuthContext'
import Notice from './Notice'

const link = ({ isActive }: { isActive: boolean }) =>
  `px-3 py-2 rounded-md text-sm font-medium ${
    isActive ? 'bg-slate-900 text-white' : 'text-slate-700 hover:bg-slate-200'
  }`

export default function Layout() {
  const { session, signOut } = useAuth()
  const me = useMe()
  const profile = me.data?.registered ? me.data : null

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <header className="border-b border-slate-200 bg-white">
        <nav className="mx-auto flex max-w-5xl flex-wrap items-center gap-2 px-4 py-3">
          <span className="mr-4 text-lg font-bold">HireLens</span>
          <NavLink to="/" end className={link}>Home</NavLink>
          {session && <NavLink to="/jobs" className={link}>Jobs</NavLink>}
          <NavLink to="/status" className={link}>Status</NavLink>
          <span className="ml-auto flex items-center gap-3 text-sm">
            {profile && (
              <span className="text-slate-600">
                {profile.org_name} · {profile.role}
              </span>
            )}
            {session ? (
              <button className="rounded-md border border-slate-300 px-3 py-1" onClick={() => void signOut()}>
                Sign out
              </button>
            ) : (
              <NavLink to="/login" className={link}>Sign in</NavLink>
            )}
          </span>
        </nav>
      </header>
      <main className="mx-auto max-w-5xl space-y-4 px-4 py-8">
        {profile?.is_demo && (
          <Notice tone="warn">You are viewing the demo organisation. It is read-only.</Notice>
        )}
        <Outlet />
      </main>
    </div>
  )
}
