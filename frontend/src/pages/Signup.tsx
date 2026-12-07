import { useState, type FormEvent } from 'react'
import { Link, Navigate } from 'react-router-dom'

import { useAuth } from '../auth/AuthContext'
import Notice from '../components/Notice'
import { supabase } from '../supabase'

export default function Signup() {
  const { session } = useAuth()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [sent, setSent] = useState(false)
  const [busy, setBusy] = useState(false)

  if (session) return <Navigate to="/onboarding" replace />

  async function onSubmit(ev: FormEvent) {
    ev.preventDefault()
    setBusy(true)
    setError(null)
    const { data, error: err } = await supabase.auth.signUp({
      email,
      password,
      options: { emailRedirectTo: window.location.origin + '/login' },
    })
    setBusy(false)
    if (err) setError(err.message)
    else if (!data.session) setSent(true) // email confirmation is on
  }

  if (sent) {
    return (
      <div className="mx-auto max-w-sm space-y-3">
        <h1 className="text-2xl font-bold">Check your email</h1>
        <Notice>
          We sent a confirmation link to {email}. Open it, then sign in to finish setting up.
        </Notice>
        <Link className="underline" to="/login">Back to sign in</Link>
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-sm space-y-4">
      <h1 className="text-2xl font-bold">Create account</h1>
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
          Password (at least 8 characters)
          <input
            type="password"
            required
            minLength={8}
            autoComplete="new-password"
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
          Create account
        </button>
      </form>
      <p className="text-center text-sm text-slate-600">
        Already registered? <Link className="underline" to="/login">Sign in</Link>
      </p>
    </div>
  )
}
