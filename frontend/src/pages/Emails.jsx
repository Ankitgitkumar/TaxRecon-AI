import { useId, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { Link, useNavigate, useOutletContext } from 'react-router-dom'
import { api } from '../api.js'
import {
  AiBadge, Avatar, CopyButton, EmptyState, ErrorBox, Gstin, Loading, Meter, Notice, StatusChip,
} from '../components.jsx'
import { formatPeriod, plural } from '../format.js'
import { ACTIVE_RUN } from '../glossary.js'
import { useAsync, useDocumentTitle } from '../hooks.js'
import { IconArrowRight, IconCheck, IconClock, IconEdit, IconMail, IconShield, IconSpinner } from '../icons.jsx'

// Same rule as the backend: these results never need a supplier email.
const NOT_FOR_SUPPLIER = new Set(['MATCHED', 'MISSING_IN_BOOKS', 'EXTRACTION_FAILED'])

function AutoTextarea(props) {
  const ref = useRef(null)
  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${el.scrollHeight + 2}px`
  }, [props.value])
  return <textarea ref={ref} rows={8} {...props} />
}

function EmailCard({ email, related, onChanged }) {
  const [subject, setSubject] = useState(email.subject)
  const [body, setBody] = useState(email.body)
  const [busy, setBusy] = useState(null)
  const [error, setError] = useState(null)
  const id = useId()
  const approved = email.status === 'APPROVED'
  const dirty = subject !== email.subject || body !== email.body
  const empty = !subject.trim() || !body.trim()
  const name = email.supplier_name || 'the supplier'

  async function act(action) {
    setBusy(action)
    setError(null)
    try {
      if (dirty) await api.updateEmail(email.id, { subject, body })
      if (action === 'approve') await api.approveEmail(email.id)
      await onChanged()
    } catch (err) {
      setError(err)
      setBusy(null)
    }
  }

  return (
    <article className={`card email-card${approved ? ' is-approved' : ''}`} aria-labelledby={`${id}-title`}>
      <header className="email-head">
        <Avatar name={email.supplier_name} size="lg" />
        <div className="email-who">
          <h3 id={`${id}-title`}>{email.supplier_name || 'Supplier'}</h3>
          <Gstin value={email.supplier_gstin} />
        </div>
        <StatusChip status={email.status} />
      </header>

      {related.length > 0 && (
        <div className="email-about">
          <span className="email-about-label">About {plural(related.length, 'invoice')}</span>
          <ul>
            {related.map((r) => (
              <li key={r.id}><span className="mono">{r.invoice_no}</span><StatusChip status={r.status} /></li>
            ))}
          </ul>
        </div>
      )}

      {approved ? (
        <div className="letter">
          <div className="letter-row"><span className="letter-label">Subject</span><p className="letter-subject">{email.subject}</p></div>
          <div className="letter-body">{email.body}</div>
        </div>
      ) : (
        <div className="compose">
          <div className="compose-hint">
            <AiBadge>Draft prepared for you</AiBadge>
            <span>Written from the problems the code found. Read it through and change anything before you approve it.</span>
          </div>
          <div className="field">
            <label htmlFor={`${id}-subject`}>Subject</label>
            <input id={`${id}-subject`} value={subject} disabled={!!busy} onChange={(e) => setSubject(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor={`${id}-body`}>Message</label>
            <AutoTextarea id={`${id}-body`} value={body} disabled={!!busy} onChange={(e) => setBody(e.target.value)} />
          </div>
          {dirty && <p className="unsaved" role="status"><IconEdit size={16} /> You have unsaved changes.</p>}
          {empty && <p className="field-error" role="alert">The subject and the message can't be empty.</p>}
        </div>
      )}

      <ErrorBox error={error} title="Couldn't save this email" />

      <footer className="email-actions">
        {approved ? (
          <>
            <p className="approved-note"><IconCheck size={18} /> Approved. Copy it into your email app and send it to {name} yourself.</p>
            <CopyButton text={`Subject: ${email.subject}\n\n${email.body}`} label="Copy email" className="btn btn-primary" />
          </>
        ) : (
          <>
            <CopyButton text={`Subject: ${subject}\n\n${body}`} label="Copy" />
            <span className="spacer" />
            <button type="button" className="btn" disabled={!dirty || !!busy || empty} onClick={() => act('save')}>
              {busy === 'save' ? 'Saving…' : 'Save changes'}
            </button>
            <button type="button" className="btn btn-primary" disabled={!!busy || empty} onClick={() => act('approve')}>
              {busy === 'approve' ? 'Approving…' : dirty ? 'Save and approve' : 'Approve'} <IconCheck size={16} />
            </button>
          </>
        )}
      </footer>
    </article>
  )
}

export default function Emails() {
  const { run, reloadRun } = useOutletContext()
  useDocumentTitle(`Supplier emails · ${formatPeriod(run.period)}`)
  const navigate = useNavigate()
  const emails = useAsync(() => api.getEmails(run.id), [run.id, run.status])
  const results = useAsync(() => api.getResults(run.id), [run.id, run.status])
  const [finishing, setFinishing] = useState(false)
  const [finishError, setFinishError] = useState(null)

  const related = useMemo(() => {
    const map = new Map()
    for (const r of results.data || []) {
      if (NOT_FOR_SUPPLIER.has(r.status)) continue
      const key = r.suggested_gstin || r.supplier_gstin
      map.set(key, [...(map.get(key) || []), r])
    }
    return map
  }, [results.data])

  if (run.status === 'AWAITING_REVIEW') {
    return (
      <div className="page card">
        <EmptyState
          icon={IconClock}
          title="Check the invoices first"
          action={<Link className="btn btn-primary" to={`/runs/${run.id}/review`}>Check invoices <IconArrowRight size={16} /></Link>}
        >
          Supplier emails are drafted after you continue. Matching has not started.
        </EmptyState>
      </div>
    )
  }
  if (ACTIVE_RUN.has(run.status)) {
    return (
      <div className="page card">
        <EmptyState icon={IconClock} title="Drafts are on their way">
          The agent writes one email for each supplier who needs to fix something, after it finishes checking your invoices.
        </EmptyState>
      </div>
    )
  }
  if (emails.loading && !emails.data) return <Loading label="Loading email drafts…" />
  if (emails.error && !emails.data) {
    return <ErrorBox error={emails.error} onRetry={emails.reload} title="Couldn't load the email drafts" />
  }

  const list = emails.data
  const approvedCount = list.filter((e) => e.status === 'APPROVED').length
  const allApproved = approvedCount === list.length
  const awaiting = run.status === 'AWAITING_APPROVAL'

  async function refresh() {
    await Promise.all([emails.reload(), reloadRun()])
  }

  async function finish() {
    setFinishing(true)
    setFinishError(null)
    try {
      await api.resumeRun(run.id)
      await reloadRun()
      navigate(`/runs/${run.id}/report`)
    } catch (err) {
      setFinishError(err)
      setFinishing(false)
    }
  }

  return (
    <div className="page emails-page">
      <section className="card" aria-labelledby="emails-title">
        <div className="card-head">
          <div>
            <h2 id="emails-title">Supplier emails</h2>
            <p className="muted">
              One draft for each supplier who needs to fix something. Each email lists the invoices, the problem and
              the fix you are asking for. Edit anything, then approve each one.
            </p>
          </div>
        </div>
        {list.length > 0 && (
          <div className="approval-progress">
            <p><strong>{approvedCount} of {list.length}</strong> approved</p>
            <Meter fraction={approvedCount / list.length} tone="good" label={`${approvedCount} of ${list.length} emails approved`} />
          </div>
        )}
        <Notice tone="info" icon={IconShield} title="Nothing is sent from this app">
          After you approve a draft, copy it into your own email app and send it to the supplier yourself.
        </Notice>
      </section>

      {!list.length && (
        <div className="card">
          <EmptyState icon={IconMail} title="No supplier emails needed">
            None of the problems in this reconciliation need a supplier to act.
          </EmptyState>
        </div>
      )}

      <div className="email-list">
        {list.map((email) => (
          <EmailCard
            key={`${email.id}-${email.status}-${email.updated_at}`}
            email={email}
            related={related.get(email.supplier_gstin) || []}
            onChanged={refresh}
          />
        ))}
      </div>

      {awaiting && (
        <div className="finish-bar" role="region" aria-label="Finish the reconciliation">
          <div className="finish-text">
            <strong>
              {allApproved
                ? (list.length ? 'All emails approved' : 'Nothing to approve')
                : `${plural(list.length - approvedCount, 'email')} still to approve`}
            </strong>
            <span>{allApproved ? 'Finish to build your tax credit report.' : 'Approve every draft to finish.'}</span>
          </div>
          <button type="button" className="btn btn-primary btn-lg" disabled={!allApproved || finishing} onClick={finish}>
            {finishing
              ? <><IconSpinner size={18} className="spin" /> Building report…</>
              : <>Finish and build report <IconArrowRight size={18} /></>}
          </button>
        </div>
      )}
      <ErrorBox error={finishError} title="Couldn't finish the reconciliation" />

      {run.status === 'COMPLETED' && (
        <Notice
          tone="good" icon={IconCheck} title="This reconciliation is complete"
          action={<Link className="btn btn-primary" to={`/runs/${run.id}/report`}>Open the report <IconArrowRight size={16} /></Link>}
        >
          Every email was approved. Remember to send them from your own email app.
        </Notice>
      )}
    </div>
  )
}
