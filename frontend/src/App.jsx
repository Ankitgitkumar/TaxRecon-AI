import { lazy, Suspense, useEffect } from 'react'
import { Link, NavLink, Navigate, Outlet, Route, Routes, useLocation } from 'react-router-dom'
import { api } from './api.js'
import { AuthProvider, safeNext, useAuth } from './auth.jsx'
import { EmptyState, Loading } from './components.jsx'
import { useAsync, useDocumentTitle } from './hooks.js'
import { BrandMark, IconArrowLeft, IconSearch } from './icons.jsx'
import Upload from './pages/Upload.jsx'
import RunLayout from './pages/RunLayout.jsx'
import RunStatus from './pages/RunStatus.jsx'
import Review from './pages/Review.jsx'
import Results from './pages/Results.jsx'
import Emails from './pages/Emails.jsx'
import { Login, Register } from './pages/Login.jsx'

// The report pulls in recharts, so it (and the guide) load only when opened.
const Report = lazy(() => import('./pages/Report.jsx'))
const Guide = lazy(() => import('./pages/Guide.jsx'))

const ENGINES = { groq: 'Groq', ollama: 'Ollama', mock: 'Offline demo mode' }

function HealthBadge() {
  const { data, error } = useAsync(() => api.health(), [])
  let state = 'checking'
  let label = 'Connecting…'
  let detail = 'Checking the server'
  if (error) {
    state = 'down'
    label = 'Offline'
    detail = 'The server cannot be reached right now'
  } else if (data) {
    const engine = ENGINES[data.llm_provider] || data.llm_provider
    state = data.db === 'ok' ? 'ok' : 'down'
    label = data.db === 'ok' ? 'Online' : 'Database offline'
    detail = `${data.db === 'ok' ? 'Database connected' : 'Database not reachable'} · AI engine: ${engine}`
  }
  return (
    <span className={`health health-${state}`} title={detail}>
      <span className="health-dot" aria-hidden="true" />
      <span className="health-label">{label}</span>
      <span className="sr-only">. {detail}</span>
    </span>
  )
}

function ScrollToTop() {
  const { pathname } = useLocation()
  useEffect(() => { window.scrollTo(0, 0) }, [pathname])
  return null
}

function NotFound() {
  useDocumentTitle('Page not found')
  return (
    <div className="page">
      <EmptyState
        icon={IconSearch}
        title="We couldn't find that page"
        action={<Link className="btn btn-primary" to="/"><IconArrowLeft size={16} /> Back to the start</Link>}
      >
        The link may be old or mistyped.
      </EmptyState>
    </div>
  )
}

function RequireAuth() {
  const { user } = useAuth()
  const location = useLocation()
  if (user === undefined) return <Loading label="Checking your session…" />
  if (!user) {
    const next = safeNext(`${location.pathname}${location.search}`)
    return <Navigate to={`/login?next=${encodeURIComponent(next)}`} replace />
  }
  return <Outlet />
}

function Shell() {
  const { user, logout } = useAuth()
  return (
    <div className="app">
      <a className="skip-link" href="#main">Skip to main content</a>
      <ScrollToTop />
      <header className="topbar">
        <div className="topbar-inner">
          <Link to="/" className="brand" aria-label="GST Recon AI home">
            <BrandMark />
            <span className="brand-name">GST Recon <span className="brand-ai">AI</span></span>
          </Link>
          <nav className="topnav" aria-label="Main">
            <NavLink to="/" end>New reconciliation</NavLink>
            <NavLink to="/guide">Guide</NavLink>
          </nav>
          <div className="user-chip">
            {user && (
              <>
                <span className="user-email" title={user.email}>{user.email}</span>
                <button type="button" className="btn btn-sm" onClick={() => logout()}>Log out</button>
              </>
            )}
            {user === null && <Link className="btn btn-sm" to="/login">Log in</Link>}
          </div>
          <HealthBadge />
        </div>
      </header>

      <main id="main" className="container" tabIndex={-1}>
        <Suspense fallback={<Loading />}>
          <Routes>
            <Route path="/login" element={<Login />} />
            <Route path="/register" element={<Register />} />
            <Route path="/guide" element={<Guide />} />
            <Route element={<RequireAuth />}>
              <Route path="/" element={<Upload />} />
              <Route path="/runs/:runId" element={<RunLayout />}>
                <Route index element={<RunStatus />} />
                <Route path="review" element={<Review />} />
                <Route path="results" element={<Results />} />
                <Route path="emails" element={<Emails />} />
                <Route path="report" element={<Report />} />
              </Route>
            </Route>
            <Route path="*" element={<NotFound />} />
          </Routes>
        </Suspense>
      </main>

      <footer className="footer">
        <div className="footer-inner">
          <div className="footer-brand">
            <BrandMark size={24} />
            <span>GST Recon AI</span>
          </div>
          <p>
            AI reads invoices, explains problems and drafts emails. Code checks, matches and calculates every amount.
            You approve. Emails are never sent from this app.
          </p>
          <p className="footer-fine">
            Built for learning and demonstration. Not tax or legal advice: always verify on the GST portal or with your tax adviser.
          </p>
        </div>
      </footer>
    </div>
  )
}

export default function App() {
  return (
    <AuthProvider>
      <Shell />
    </AuthProvider>
  )
}
