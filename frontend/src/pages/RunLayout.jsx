import { Suspense } from 'react'
import { Link, Outlet, useParams } from 'react-router-dom'
import { api } from '../api.js'
import { CopyButton, ErrorBox, Gstin, Loading, RunTabs, StatusChip } from '../components.jsx'
import { formatDateTime, formatPeriod, shortId } from '../format.js'
import { ACTIVE_RUN, stateOf } from '../glossary.js'
import { useAsync, useInterval } from '../hooks.js'
import { IconArrowLeft } from '../icons.jsx'

// Shared header + tabs for one reconciliation. Polls while the agent is working.
export default function RunLayout() {
  const { runId } = useParams()
  const { data: run, error, loading, reload } = useAsync(() => api.getRun(runId), [runId])
  useInterval(reload, 2000, !!run && ACTIVE_RUN.has(run.status))

  if (loading && !run) return <Loading label="Loading this reconciliation…" />
  if (!run) {
    return (
      <div className="page">
        <ErrorBox error={error} onRetry={reload} title="We couldn't open this reconciliation">
          <p><Link to="/"><IconArrowLeft size={14} /> Back to the start</Link></p>
        </ErrorBox>
      </div>
    )
  }

  return (
    <div className="run">
      <nav className="breadcrumb" aria-label="Breadcrumb">
        <Link to="/">Home</Link>
        <span aria-hidden="true">/</span>
        <span aria-current="page">Reconciliation · {formatPeriod(run.period)}</span>
      </nav>
      <header className="run-head">
        <div>
          <p className="eyebrow">Reconciliation for</p>
          <h1 className="display-sm">{formatPeriod(run.period)}</h1>
          <p className="run-meta">
            Started {formatDateTime(run.created_at)}
            <span className="dot-sep" aria-hidden="true">·</span>
            Reference <span className="mono">{shortId(run.id)}</span>
            <CopyButton text={run.id} label="Copy full ID" done="ID copied" className="btn btn-link btn-xs" />
          </p>
          <p className="run-meta">
            Buyer {run.buyer_gstin ? <Gstin value={run.buyer_gstin} /> : <span className="muted">GSTIN not on the file</span>}
            {run.buyer_state_code && (
              <>
                <span className="dot-sep" aria-hidden="true">·</span>
                State {stateOf(run.buyer_state_code) || run.buyer_state_code} ({run.buyer_state_code})
              </>
            )}
          </p>
        </div>
        <StatusChip status={run.status} size="lg" />
      </header>
      <RunTabs run={run} />
      {error && <ErrorBox error={error} onRetry={reload} title="Lost connection. Showing the last known state." />}
      {/* The report's chart code loads on demand; keep the header and tabs on screen meanwhile. */}
      <Suspense fallback={<Loading label="Loading…" />}>
        <Outlet context={{ run, reloadRun: reload }} />
      </Suspense>
    </div>
  )
}
