const API_URL = (import.meta.env.VITE_API_URL ?? 'http://localhost:8000').replace(/\/$/, '')

export type Health = { status: string; database: string; version: string }

export async function fetchHealth(): Promise<Health> {
  const res = await fetch(`${API_URL}/health`)
  // 503 still carries a JSON body describing what is degraded.
  const body = (await res.json()) as Health
  if (!res.ok && !body.status) throw new Error(`HTTP ${res.status}`)
  return body
}

export { API_URL }
