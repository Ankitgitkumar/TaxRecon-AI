import { Link, useOutletContext } from 'react-router-dom'
import { ErrorBox, Notice, StatCard, StatusChip, Term, Tidy } from '../components.jsx'
import { formatPeriod, plural } from '../format.js'
import { ACTIVE_RUN, severityRank } from '../glossary.js'
import { useDocumentTitle } from '../hooks.js'
import {
  IconArrowRight, IconCheck, IconData, IconFile, IconList, IconMail, IconShield, IconSparkle, IconX,
} from '../icons.jsx'

const STEPS = [
  {
    title: 'Files received',
    text: (c) => (c.invoices
      ? `${plural(c.invoices, 'invoice PDF')} and a GSTR-2B with ${plural(c.gstr2b_entries, 'entry', 'entries')}.`
      : 'Your invoice PDFs and the GSTR-2B file.'),
  },
  {
    title: 'Check the invoices',
    text: (c) => (c.invoices
      ? `${c.extracted ?? 0} of ${c.invoices} read. Correct anything wrong, then continue. Nothing is matched yet.`
      : 'AI reads each invoice. You correct the fields before matching starts.'),
  },
  {
    title: 'Code checks and drafts',
    text: () => 'Code validates and matches. AI explains each problem and drafts the supplier emails.',
  },
  {
    title: 'Approve the emails',
    text: (c) => (c.emails
      ? `Check the results and approve ${plural(c.emails, 'supplier email')}.`
      : 'Check the results and approve the supplier emails.'),
  },
  {
    title: 'Report ready',
    text: () => 'See how much tax credit is safe to claim, and what is on hold until suppliers fix their invoices.',
  },
]

const CURRENT_STEP = {
  PENDING: 0, PROCESSING: 1, AWAITING_REVIEW: 1, AWAITING_APPROVAL: 3, COMPLETED: 5, FAILED: 1,
}

function Timeline({ status, counts }) {
  const current = CURRENT_STEP[status] ?? 0
  return (
    <ol className="timeline">
      {STEPS.map((step, i) => {
        let state = i < current ? 'done' : i === current ? 'current' : 'todo'
        if (status === 'FAILED' && i === 1) state = 'failed'
        return (
          <li key={step.title} className={`timeline-step is-${state}`} aria-current={state === 'current' ? 'step' : undefined}>
            <span className="timeline-dot" aria-hidden="true">
              {state === 'done' && <IconCheck size={14} />}
              {state === 'failed' && <IconX size={14} />}
              {(state === 'current' || state === 'todo') && i + 1}
            </span>
            <div className="timeline-body">
              <h3>
                {step.title}
                <span className="sr-only">
                  {{ done: ' (done)', current: ' (in progress)', todo: ' (not started)', failed: ' (failed)' }[state]}
                </span>
              </h3>
              <p><Tidy>{step.text(counts)}</Tidy></p>
            </div>
          </li>
        )
      })}
    </ol>
  )
}

function AgentWorking({ status }) {
  return (
    <div className="agent-panel">
      <div className="agent-orb" aria-hidden="true"><IconSparkle size={24} /></div>
      <div className="agent-text">
        <h2>{status === 'PENDING' ? 'Getting started…' : 'The agent is working on your invoices'}</h2>
        <p>
          {status === 'PENDING'
            ? 'The run is queued. This page updates by itself, so you can stay here or come back later.'
            : 'The agent is reading invoices or, after you continue, checking and matching them. This page updates by itself.'}
        </p>
        <div className="progress-indeterminate" role="progressbar" aria-label="Working on your reconciliation">
          <span />
        </div>
      </div>
    </div>
  )
}

function Outcome({ run }) {
  const byStatus = run.counts.results_by_status || {}
  const total = run.counts.results || 0
  if (!total) return null
  const matched = byStatus.MATCHED || 0
  const codes = Object.keys(byStatus).sort((a, b) => severityRank(a) - severityRank(b))
  return (
    <section className="card" aria-labelledby="outcome-title">
      <div className="card-head">
        <div>
          <h2 id="outcome-title">What we found</h2>
          <p className="muted">
            {plural(total, 'invoice')} checked: <strong>{matched} matched</strong>
            {total - matched > 0 && <>, <strong>{total - matched} need attention</strong></>}.
            Select a result to see those invoices.
          </p>
        </div>
      </div>
      <ul className="outcome-list">
        {codes.map((code) => (
          <li key={code}>
            <Link to={`/runs/${run.id}/results?status=${code}`} className="outcome-item">
              <StatusChip status={code} />
              <span className="outcome-count">{byStatus[code]}</span>
              <IconArrowRight size={16} className="outcome-arrow" />
            </Link>
          </li>
        ))}
      </ul>
    </section>
  )
}

export default function RunStatus() {
  const { run } = useOutletContext()
  useDocumentTitle(`Progress · ${formatPeriod(run.period)}`)
  const c = run.counts || {}
  const active = ACTIVE_RUN.has(run.status)

  return (
    <div className="page">
      {active && <AgentWorking status={run.status} />}

      {run.status === 'AWAITING_REVIEW' && (
        <Notice
          tone="warning" icon={IconFile} title="Check the invoices before matching"
          action={(
            <Link className="btn btn-primary" to={`/runs/${run.id}/review`}>
              Check invoices <IconArrowRight size={16} />
            </Link>
          )}
        >
          AI has read the invoices. Correct any field that looks wrong, then continue. Results and supplier emails appear only after that.
        </Notice>
      )}
      {run.status === 'AWAITING_APPROVAL' && (
        <Notice
          tone="warning" icon={IconMail} title="Ready for your review"
          action={(
            <div className="btn-row">
              <Link className="btn" to={`/runs/${run.id}/results`}>See results</Link>
              <Link className="btn btn-primary" to={`/runs/${run.id}/emails`}>Review supplier emails <IconArrowRight size={16} /></Link>
            </div>
          )}
        >
          The checks are done. Look through the results, then approve each supplier email to finish and build the report.
        </Notice>
      )}
      {run.status === 'COMPLETED' && (
        <Notice
          tone="good" icon={IconCheck} title="All done"
          action={(
            <div className="btn-row">
              <Link className="btn" to={`/runs/${run.id}/results`}>See results</Link>
              <Link className="btn btn-primary" to={`/runs/${run.id}/report`}>Open the report <IconArrowRight size={16} /></Link>
            </div>
          )}
        >
          Every supplier email is approved and your tax credit report is ready.
        </Notice>
      )}
      {run.status === 'FAILED' && (
        <ErrorBox error={new Error(run.error || 'The run stopped because of an error.')} title="This reconciliation could not finish">
          <p>Check that the files are for the same month and that the PDFs contain text, then <Link to="/">start a new reconciliation</Link>.</p>
        </ErrorBox>
      )}

      <div className="progress-grid">
        <section className="card" aria-labelledby="steps-title">
          <h2 id="steps-title">Progress</h2>
          <Timeline status={run.status} counts={c} />
        </section>

        <section className="card" aria-labelledby="numbers-title">
          <h2 id="numbers-title">In numbers</h2>
          <div className="mini-stats">
            <StatCard icon={IconFile} label="Invoices uploaded" value={c.invoices ?? 0} hint="PDF files" />
            <StatCard
              icon={IconSparkle} label="Read by AI" value={c.extracted ?? 0}
              hint={c.extraction_failed ? `${c.extraction_failed} could not be read` : 'None failed'}
              tone={c.extraction_failed ? 'critical' : undefined}
            />
            <StatCard icon={IconData} label={<>Entries in <Term id="gstr2b" /></>} value={c.gstr2b_entries ?? 0} hint="Reported by suppliers" />
            <StatCard icon={IconList} label="Invoices checked" value={c.results ?? 0} hint="Includes ones found only in GSTR-2B" />
            <StatCard
              icon={IconMail} label="Supplier emails approved"
              value={c.emails ? `${c.emails_approved} of ${c.emails}` : '0'}
              hint={c.emails ? 'Approve all to finish' : active ? 'Drafted after the checks' : 'No emails needed'}
            />
            <StatCard icon={IconShield} label="Emails sent by this app" value="0" hint="You send them yourself" />
          </div>
        </section>
      </div>

      <Outcome run={run} />
    </div>
  )
}
