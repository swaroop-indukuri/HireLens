import { Route, Routes } from 'react-router-dom'

import RequireAuth from './auth/RequireAuth'
import Layout from './components/Layout'
import Board from './pages/Board'
import CandidatePage from './pages/CandidatePage'
import Candidates from './pages/Candidates'
import Compare from './pages/Compare'
import Home from './pages/Home'
import JobDetail from './pages/JobDetail'
import JobNew from './pages/JobNew'
import Jobs from './pages/Jobs'
import Login from './pages/Login'
import NotFound from './pages/NotFound'
import Onboarding from './pages/Onboarding'
import Signup from './pages/Signup'
import Status from './pages/Status'

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Home />} />
        <Route path="status" element={<Status />} />
        <Route path="login" element={<Login />} />
        <Route path="signup" element={<Signup />} />
        <Route path="onboarding" element={<Onboarding />} />
        <Route element={<RequireAuth />}>
          <Route path="jobs" element={<Jobs />} />
          <Route path="jobs/new" element={<JobNew />} />
          <Route path="jobs/:jobId" element={<JobDetail />} />
          <Route path="jobs/:jobId/candidates" element={<Candidates />} />
          <Route path="jobs/:jobId/board" element={<Board />} />
          <Route path="jobs/:jobId/compare" element={<Compare />} />
          <Route path="candidates/:candidateId" element={<CandidatePage />} />
        </Route>
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  )
}
