import { useState, type FormEvent } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'

import { useAuth } from '../auth/AuthContext'
import Notice from '../components/Notice'
import { authConfigured, supabase } from '../supabase'

export default function Login() {
  const { session } = useAuth()
  const navigate = useNavigate()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  if (session) return <Navigate to="/jobs" replace />

  async function signIn(e: string, p: string) {
    setBusy(true)
    setError(null)
    const { error: err } = await supabase.auth.signInWithPassword({ email: e, password: p })
    setBusy(false)
    if (err) setError(err.message)
    else navigate('/jobs')
  }

  function onSubmit(ev: FormEvent) {
    ev.preventDefault()
    void signIn(email, password)
  }

  function tryDemo() {
    const demoEmail = import.meta.env.VITE_DEMO_EMAIL as string | undefined
    const demoPassword = import.meta.env.VITE_DEMO_PASSWORD as string | undefined
    if (!demoEmail || !demoPassword) {
      setError('The demo is not set up yet.')
      return
    }
    void signIn(demoEmail, demoPassword)
  }

  return (
    <div className="mx-auto max-w-sm space-y-4">
      <h1 className="text-2xl font-bold">Sign in</h1>
      {!authConfigured && <Notice tone="warn">Supabase is not configured (see .env.example).</Notice>}
      <form onSubmit={onSubmit} className="space-y-3">
        <label className="block text-sm">
          Email
          <input
            type="email"
            required
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2"
          />
        </label>
        <label className="block text-sm">
          Password
          <input
            type="password"
            required
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2"
          />
        </label>
        {error && <Notice tone="error">{error}</Notice>}
        <button
          type="submit"
          disabled={busy}
          className="w-full rounded-md bg-slate-900 px-4 py-2 text-white disabled:opacity-50"
        >
          Sign in
        </button>
      </form>
      <button
        type="button"
        onClick={tryDemo}
        disabled={busy}
        className="w-full rounded-md border border-slate-300 bg-white px-4 py-2 disabled:opacity-50"
      >
        Try demo
      </button>
      <p className="text-center text-sm text-slate-600">
        No account? <Link className="underline" to="/signup">Create one</Link>
      </p>
    </div>
  )
}
