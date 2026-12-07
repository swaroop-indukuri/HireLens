type Span = { start: number; end: number }

/** The resume text with evidence quotes marked. Overlapping spans are merged. */
export default function Highlighted({ text, spans }: { text: string; spans: Span[] }) {
  const sorted = [...spans].sort((a, b) => a.start - b.start)
  const merged: Span[] = []
  for (const s of sorted) {
    const last = merged[merged.length - 1]
    if (last && s.start <= last.end) last.end = Math.max(last.end, s.end)
    else merged.push({ ...s })
  }
  const parts: React.ReactNode[] = []
  let at = 0
  merged.forEach((s, i) => {
    if (s.start > at) parts.push(text.slice(at, s.start))
    parts.push(
      <mark key={i} className="rounded bg-yellow-200 px-0.5">
        {text.slice(s.start, s.end)}
      </mark>,
    )
    at = s.end
  })
  parts.push(text.slice(at))
  return <pre className="whitespace-pre-wrap break-words font-sans text-sm leading-relaxed">{parts}</pre>
}
