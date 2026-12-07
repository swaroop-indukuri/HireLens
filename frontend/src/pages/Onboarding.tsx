import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'

import { apiFetch, ApiError } from '../api'
import { useAuth, useMe, type Me } from '../auth/AuthContext'
import Notice, { WakingUp } from '../components/Notice'

export default function Onboarding() {
  const { session, loading, signOut } = useAuth()
  const me = useMe()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const [orgName, setOrgName] = useState('')

  const create = useMutation({
    mutationFn: () =>
      apiFetch<Me>('/auth/bootstrap', { method: 'POST', body: JSON.stringify({ org_name: orgName }) }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ['me'] })
      navigate('/jobs')
    },
  })

  if (loading) return <p className="text-slate-600">Loading…</p>
  if (!session) return <Navigate to="/login" replace />
  if (me.isPending) return <WakingUp />
  if (me.isError) return <Notice tone="error">Could not reach the server. {me.error.message}</Notice>
  if (me.data.registered) return <Navigate to="/jobs" replace />

  if (!me.data.can_create_org) {
    return (
      <div className="mx-auto max-w-md space-y-3">
        <h1 className="text-2xl font-bold">Ask your admin for an invite</h1>
        <Notice>
          Your account ({me.data.email}) is not part of an organisation yet. Ask your organisation's
          admin to invite you.
        </Notice>
        <button className="underline" onClick={() => void signOut()}>Sign out</button>
      </div>
    )
  }

  function onSubmit(ev: FormEvent) {
    ev.preventDefault()
    create.mutate()
  }

  const message =
    create.error instanceof ApiError && create.error.status === 403
      ? 'Sign-ups are closed. Ask your admin for an invite.'
      : create.error?.message

  return (
    <div className="mx-auto max-w-md space-y-4">
      <h1 className="text-2xl font-bold">Set up your organisation</h1>
      <p className="text-slate-600">You will be its admin. Only your team will see its data.</p>
      <form onSubmit={onSubmit} className="space-y-3">
        <label className="block text-sm">
          Organisation name
          <input
            required
            minLength={2}
            value={orgName}
            onChange={(e) => setOrgName(e.target.value)}
            className="mt-1 w-full rounded-md border border-slate-300 px-3 py-2"
          />
        </label>
        {message && <Notice tone="error">{message}</Notice>}
        <button
          type="submit"
          disabled={create.isPending}
          className="w-full rounded-md bg-slate-900 px-4 py-2 text-white disabled:opacity-50"
        >
          Create organisation
        </button>
      </form>
    </div>
  )
}
