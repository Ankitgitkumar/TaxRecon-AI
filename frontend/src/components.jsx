import { useCallback, useEffect, useId, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { NavLink } from 'react-router-dom'
import { GLOSSARY, GSTIN_PARTS, stateOf, statusInfo } from './glossary.js'
import { initials } from './format.js'
import {
  IconAlert, IconCheck, IconClock, IconCopy, IconFile, IconInfo, IconList, IconMail, IconChart, IconPin, IconRefresh,
  IconShield, IconSparkle, IconUpload,
} from './icons.jsx'

/* ---------- Text ---------- */

// Keep GST names such as 'GSTR-2B' on one line, so they never break at the hyphen.
const NO_BREAK = /(GSTR-2B|GSTR-1|CGST \+ SGST|Section \d+\([^)]*\)(?:\([^)]*\))?)/g

export function Tidy({ children }) {
  if (typeof children !== 'string') return children ?? null
  return children.split(NO_BREAK).map((part, i) => (i % 2 ? <span key={i} className="nowrap">{part}</span> : part))
}

/* ---------- Status ---------- */

function ChipGlyph({ tone }) {
  const common = {
    width: 10, height: 10, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 3.4,
    strokeLinecap: 'round', strokeLinejoin: 'round', 'aria-hidden': true, focusable: 'false',
  }
  if (tone === 'good') return <svg {...common}><path d="m5 12.5 4.5 4.5L19 7.5" /></svg>
  if (tone === 'critical') return <svg {...common}><path d="M7 7l10 10M17 7 7 17" /></svg>
  if (tone === 'warning' || tone === 'serious') return <svg {...common}><path d="M12 5v8.5" /><path d="M12 19v.2" /></svg>
  if (tone === 'info') return <svg {...common} className="spin"><path d="M12 4a8 8 0 1 1-8 8" /></svg>
  return <svg {...common}><circle cx="12" cy="12" r="4" fill="currentColor" stroke="none" /></svg>
}

// Status is always shown as icon + words, never colour alone.
export function StatusChip({ status, size }) {
  const { label, tone } = statusInfo(status)
  return (
    <span className={`chip chip-${tone}${size === 'lg' ? ' chip-lg' : ''}`}>
      <span className="chip-icon"><ChipGlyph tone={tone} /></span>
      {label}
    </span>
  )
}

/* ---------- Loading, errors, empty states, notices ---------- */

export function Loading({ label = 'Loading…', lines = 3 }) {
  return (
    <div className="loading" role="status" aria-live="polite">
      <div className="skeleton-card" aria-hidden="true">
        <div className="skeleton skeleton-title" />
        {Array.from({ length: lines }, (_, i) => (
          <div key={i} className="skeleton skeleton-line" style={{ width: `${94 - i * 16}%` }} />
        ))}
      </div>
      <p className="loading-label">{label}</p>
    </div>
  )
}

function friendlyError(error) {
  const message = error?.message || String(error)
  if (/failed to fetch|networkerror|load failed/i.test(message)) {
    return "We couldn't reach the server. If the app was asleep it can take up to a minute to wake up, so please try again."
  }
  if (/not found/i.test(message)) return "We couldn't find what you were looking for. It may have been removed."
  return message
}

export function ErrorBox({ error, onRetry, title = 'Something went wrong', children }) {
  if (!error) return null
  // Retrying can't bring back something that doesn't exist.
  const notFound = /not found/i.test(error?.message || '')
  return (
    <div className="notice notice-critical" role="alert">
      <span className="notice-icon"><IconAlert size={20} /></span>
      <div className="notice-body">
        <strong>{title}</strong>
        <p>{friendlyError(error)}</p>
        {children}
      </div>
      {onRetry && !notFound && (
        <button type="button" className="btn btn-sm" onClick={onRetry}>
          <IconRefresh size={16} /> Try again
        </button>
      )}
    </div>
  )
}

export function Notice({ tone = 'info', icon: Icon = IconInfo, title, children, action }) {
  return (
    <div className={`notice notice-${tone}`}>
      <span className="notice-icon"><Icon size={20} /></span>
      <div className="notice-body">
        {title && <strong>{title}</strong>}
        {children && <div className="notice-text"><Tidy>{children}</Tidy></div>}
      </div>
      {action && <div className="notice-action">{action}</div>}
    </div>
  )
}

export function EmptyState({ icon: Icon = IconInfo, title, children, action }) {
  return (
    <div className="empty">
      <span className="empty-icon"><Icon size={26} /></span>
      <h3>{title}</h3>
      {children && <p><Tidy>{children}</Tidy></p>}
      {action}
    </div>
  )
}

/* ---------- Glossary terms ---------- */

// A word with a plain-English definition: hover or keyboard focus on desktop, tap on touch screens.
export function Term({ id, children }) {
  const entry = GLOSSARY[id]
  const ref = useRef(null)
  const pointer = useRef('mouse')
  const tipId = useId()
  const [pos, setPos] = useState(null)

  const show = useCallback(() => {
    const r = ref.current?.getBoundingClientRect()
    if (!r) return
    const width = Math.min(300, window.innerWidth - 24)
    const left = Math.min(Math.max(12, r.left + r.width / 2 - width / 2), window.innerWidth - width - 12)
    setPos(r.bottom < window.innerHeight * 0.6
      ? { left, width, top: r.bottom + 8 }
      : { left, width, bottom: window.innerHeight - r.top + 8 })
  }, [])
  const hide = useCallback(() => setPos(null), [])

  useEffect(() => {
    if (!pos) return undefined
    const onKey = (e) => { if (e.key === 'Escape') hide() }
    const onDown = (e) => { if (!ref.current?.contains(e.target)) hide() }
    window.addEventListener('scroll', hide, true)
    window.addEventListener('resize', hide)
    window.addEventListener('keydown', onKey)
    document.addEventListener('pointerdown', onDown)
    return () => {
      window.removeEventListener('scroll', hide, true)
      window.removeEventListener('resize', hide)
      window.removeEventListener('keydown', onKey)
      document.removeEventListener('pointerdown', onDown)
    }
  }, [pos, hide])

  if (!entry) return children
  return (
    <>
      <button
        type="button" ref={ref} className="term" aria-describedby={pos ? tipId : undefined}
        onPointerDown={(e) => { pointer.current = e.pointerType }}
        onPointerEnter={(e) => { if (e.pointerType === 'mouse') show() }}
        onPointerLeave={(e) => { if (e.pointerType === 'mouse') hide() }}
        onFocus={(e) => { if (e.target.matches(':focus-visible')) show() }}
        onBlur={hide}
        onClick={(e) => {
          e.stopPropagation()
          if (pointer.current === 'mouse') show()
          else if (pos) hide()
          else show()
        }}
      >
        {children ?? entry.term}
      </button>
      {pos && createPortal(
        <div id={tipId} role="tooltip" className="term-pop" style={pos}>
          <strong>{entry.term}</strong>
          {entry.full && <span className="term-full">{entry.full}</span>}
          <span className="term-text"><Tidy>{entry.text}</Tidy></span>
        </div>,
        document.body,
      )}
    </>
  )
}

/* ---------- GSTIN and supplier ---------- */

// A GSTIN spaced into its parts (state · PAN · entity · Z · check), with the state named.
// When `compare` is given, characters that differ from it are highlighted.
export function Gstin({ value, compare, showState = true, large }) {
  if (!value) return <span className="gstin-missing">GSTIN not available</span>
  const v = value.toUpperCase()
  const other = compare && compare.length === v.length ? compare.toUpperCase() : null
  const parts = v.length === 15 ? GSTIN_PARTS : [{ start: 0, end: v.length }]
  const state = showState ? stateOf(v) : null
  return (
    <span className={`gstin-wrap${large ? ' gstin-large' : ''}`}>
      <span className="gstin">
        {parts.map(({ start, end }) => (
          <span className="gstin-seg" key={start}>
            {[...v.slice(start, end)].map((ch, i) => (other && other[start + i] !== ch
              ? <mark key={i} title={`Differs: ${other[start + i]} expected`}>{ch}</mark>
              : <span key={i}>{ch}</span>))}
          </span>
        ))}
      </span>
      {state && (
        <span className="gstin-state" title={`Registered in ${state}: the first two digits are the state code`}>
          <IconPin size={12} /><span className="sr-only">Registered in </span>{state}
        </span>
      )}
    </span>
  )
}

export function Avatar({ name, size }) {
  return <span className={`avatar${size === 'lg' ? ' avatar-lg' : ''}`} aria-hidden="true">{initials(name)}</span>
}

export function Supplier({ name, gstin, compare, size, hideGstin }) {
  return (
    <span className="supplier">
      <Avatar name={name} size={size} />
      <span className="supplier-text">
        <span className="supplier-name">{name || 'Unknown supplier'}</span>
        {!hideGstin && <Gstin value={gstin} compare={compare} />}
      </span>
    </span>
  )
}

/* ---------- AI, copy, stats ---------- */

export function AiBadge({ children = 'AI' }) {
  return (
    <span className="ai-badge">
      <IconSparkle size={14} />
      {children}
    </span>
  )
}

function copyFallback(text) {
  const area = document.createElement('textarea')
  area.value = text
  area.setAttribute('readonly', '')
  area.style.position = 'fixed'
  area.style.opacity = '0'
  document.body.appendChild(area)
  area.select()
  document.execCommand('copy')
  area.remove()
}

export function CopyButton({ text, label = 'Copy', done = 'Copied', className = 'btn' }) {
  const [copied, setCopied] = useState(false)
  const timer = useRef(null)
  useEffect(() => () => clearTimeout(timer.current), [])

  async function copy() {
    try {
      await navigator.clipboard.writeText(text)
    } catch {
      copyFallback(text)
    }
    setCopied(true)
    clearTimeout(timer.current)
    timer.current = setTimeout(() => setCopied(false), 1800)
  }

  return (
    <button type="button" className={className} onClick={copy}>
      {copied ? <IconCheck size={16} /> : <IconCopy size={16} />}
      <span aria-live="polite">{copied ? done : label}</span>
    </button>
  )
}

export function StatCard({ label, value, hint, tone, icon: Icon }) {
  return (
    <div className={`stat${tone ? ` stat-${tone}` : ''}`}>
      <div className="stat-top">
        {Icon && <span className="stat-icon"><Icon size={16} /></span>}
        <span className="stat-label">{label}</span>
      </div>
      <div className="stat-value">{value}</div>
      {hint && <div className="stat-hint"><Tidy>{hint}</Tidy></div>}
    </div>
  )
}

// A display-only bar. `fraction` is for width; the numbers people read come from the API.
export function Meter({ fraction, label, tone = 'accent' }) {
  const pct = Math.max(0, Math.min(1, Number.isFinite(fraction) ? fraction : 0)) * 100
  return (
    <div className={`meter meter-${tone}`} role="img" aria-label={label}>
      <div className="meter-fill" style={{ width: `${pct}%` }} />
    </div>
  )
}

/* ---------- Run navigation ---------- */

export function RunTabs({ run }) {
  const c = run.counts || {}
  const tabs = [
    { to: '', label: 'Progress', Icon: IconClock },
    { to: '/review', label: 'Check invoices', Icon: IconFile, badge: c.invoices || null },
    { to: '/results', label: 'Results', Icon: IconList, badge: c.results || null },
    { to: '/emails', label: 'Supplier emails', Icon: IconMail, badge: c.emails ? `${c.emails_approved}/${c.emails}` : null },
    { to: '/report', label: 'Report', Icon: IconChart },
  ]
  return (
    <nav className="run-tabs" aria-label="Reconciliation sections">
      {tabs.map(({ to, label, Icon, badge }) => (
        <NavLink key={label} end to={`/runs/${run.id}${to}`} className={({ isActive }) => `run-tab${isActive ? ' active' : ''}`}>
          <Icon size={18} />
          <span>{label}</span>
          {badge != null && <span className="run-tab-badge">{badge}</span>}
        </NavLink>
      ))}
    </nav>
  )
}

/* ---------- How it works ---------- */

const HOW = [
  { Icon: IconUpload, title: 'You upload', text: 'Your purchase invoice PDFs and the GSTR-2B file for the same month.' },
  { Icon: IconSparkle, title: 'AI reads', text: 'AI reads each invoice. You check the supplier, GST number, date and amounts before anything is matched.', ai: true },
  { Icon: IconShield, title: 'Code checks', text: 'After you continue, code checks GST numbers and tax maths and matches every invoice with GSTR-2B. Every rupee is calculated here, never by AI.' },
  { Icon: IconMail, title: 'You decide', text: 'You read plain-English explanations, approve the supplier emails and get your report. Nothing is emailed.' },
]

export function HowItWorks() {
  return (
    <ol className="how-steps">
      {HOW.map(({ Icon, title, text, ai }, i) => (
        <li key={title} className={`how-step${ai ? ' how-step-ai' : ''}`}>
          <span className="how-icon"><Icon size={22} /></span>
          <span className="how-num">Step {i + 1}</span>
          <h3>{title}</h3>
          <p><Tidy>{text}</Tidy></p>
        </li>
      ))}
    </ol>
  )
}
