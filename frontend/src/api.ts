import { supabase } from './supabase'

const API_URL = (import.meta.env.VITE_API_URL ?? 'http://localhost:8000').replace(/\/$/, '')

export type Health = { status: string; database: string; version: string }

export async function fetchHealth(): Promise<Health> {
  const res = await fetch(`${API_URL}/health`)
  // 503 still carries a JSON body describing what is degraded.
  const body = (await res.json()) as Health
  if (!res.ok && !body.status) throw new Error(`HTTP ${res.status}`)
  return body
}

export class ApiError extends Error {
  status: number
  /** The raw `detail` from the API: a string, or an object such as {code, message, ...}. */
  detail: unknown
  constructor(status: number, message: string, detail?: unknown) {
    super(message)
    this.status = status
    this.detail = detail
  }
}

/** Call the API with the signed-in user's access token. */
export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const { data } = await supabase.auth.getSession()
  const headers = new Headers(init.headers)
  if (data.session) headers.set('Authorization', `Bearer ${data.session.access_token}`)
  // FormData sets its own multipart boundary header.
  if (init.body && !(init.body instanceof FormData)) headers.set('Content-Type', 'application/json')
  const res = await fetch(`${API_URL}${path}`, { ...init, headers })
  if (!res.ok) {
    let message = `HTTP ${res.status}`
    let detail: unknown
    try {
      const body = await res.json()
      detail = body.detail
      if (typeof detail === 'string') message = detail
      else if (detail && typeof (detail as { message?: unknown }).message === 'string')
        message = (detail as { message: string }).message
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, message, detail)
  }
  return res.status === 204 ? (undefined as T) : ((await res.json()) as T)
}

export { API_URL }
