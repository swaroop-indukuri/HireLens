import { NavLink } from 'react-router-dom'

const link = ({ isActive }: { isActive: boolean }) =>
  `rounded px-3 py-1.5 text-sm ${isActive ? 'bg-slate-900 text-white' : 'bg-white text-slate-700 hover:bg-slate-100 border border-slate-200'}`

export default function JobNav({ jobId }: { jobId: string }) {
  return (
    <nav aria-label="Job sections" className="flex flex-wrap gap-2">
      <NavLink end to={`/jobs/${jobId}`} className={link}>
        Overview
      </NavLink>
      <NavLink to={`/jobs/${jobId}/candidates`} className={link}>
        Candidates
      </NavLink>
      <NavLink to={`/jobs/${jobId}/board`} className={link}>
        Pipeline
      </NavLink>
    </nav>
  )
}
