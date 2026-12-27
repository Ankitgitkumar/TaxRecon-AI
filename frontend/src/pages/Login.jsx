import { useState } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { safeNext, useAuth } from '../auth.jsx'
import { ErrorBox, Loading } from '../components.jsx'
import { useDocumentTitle } from '../hooks.js'

function AuthForm({ mode }) {
  const isRegister = mode === 'register'
  useDocumentTitle(isRegister ? 'Create an account' : 'Log in')
  const { user, login, register } = useAuth()
  const navigate = useNavigate()
  const next = safeNext(new URLSearchParams(useLocation().search).get('next'))
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  if (user === undefined) return <Loading label="Checking your session…" />
  if (user) return <Navigate to={next} replace />

  async function submit(event) {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      if (isRegister) await register(email, password)
      else await login(email, password)
      navigate(next, { replace: true })
    } catch (err) {
      setError(err)
      setBusy(false)
    }
  }

  const other = isRegister ? '/login' : '/register'
  const otherLabel = isRegister ? 'Log in' : 'Create an account'

  return (
    <div className="page auth-wrap">
      <section className="card">
        <p className="eyebrow">{isRegister ? 'New account' : 'Welcome back'}</p>
        <h1 className="display-sm">{isRegister ? 'Create an account' : 'Log in'}</h1>
        <p className="muted">
          {isRegister
            ? 'Your reconciliations stay on this account. No email verification.'
            : 'Use the email and password you registered with.'}
        </p>
        <form onSubmit={submit}>
          <div className="field">
            <label htmlFor="email">Email</label>
            <input
              id="email" type="email" autoComplete="username" required value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </div>
          <div className="field">
            <label htmlFor="password">Password</label>
            <input
              id="password" type="password" autoComplete={isRegister ? 'new-password' : 'current-password'}
              required minLength={8} maxLength={128} value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
            {isRegister && <span className="muted small">At least 8 characters.</span>}
          </div>
          <button type="submit" className="btn btn-primary btn-block" disabled={busy}>
            {busy ? 'Please wait…' : isRegister ? 'Create account' : 'Log in'}
          </button>
        </form>
        <ErrorBox error={error} title={isRegister ? "We couldn't create the account" : "We couldn't log you in"} />
        <p className="muted">
          <Link to={`${other}?next=${encodeURIComponent(next)}`}>{otherLabel}</Link>
        </p>
      </section>
    </div>
  )
}

export function Login() {
  return <AuthForm mode="login" />
}

export function Register() {
  return <AuthForm mode="register" />
}
