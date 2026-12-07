import type { ReactNode } from 'react'

const tones = {
  info: 'bg-sky-50 text-sky-900 border-sky-200',
  warn: 'bg-amber-50 text-amber-900 border-amber-200',
  error: 'bg-red-50 text-red-900 border-red-200',
}

export default function Notice({
  tone = 'info',
  children,
}: {
  tone?: keyof typeof tones
  children: ReactNode
}) {
  return (
    <div role={tone === 'error' ? 'alert' : 'status'} className={`rounded-lg border p-3 text-sm ${tones[tone]}`}>
      {children}
    </div>
  )
}

export function WakingUp() {
  return (
    <Notice tone="warn">
      Connecting to the server… it sleeps when idle and can take up to a minute to wake.
    </Notice>
  )
}
