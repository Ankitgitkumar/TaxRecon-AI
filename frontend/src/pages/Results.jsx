import { useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { Link, useOutletContext, useSearchParams } from 'react-router-dom'
import { api } from '../api.js'
import { AiBadge, EmptyState, ErrorBox, Gstin, Loading, StatusChip, Supplier, Term, Tidy } from '../components.jsx'
import { formatDate, formatINR, formatPeriod, isZero, plural, readable } from '../format.js'
import { ACTIVE_RUN, severityRank, statusInfo } from '../glossary.js'
import { useAsync, useDocumentTitle } from '../hooks.js'
import { IconArrowLeft, IconArrowRight, IconCheck, IconClock, IconSearch, IconX } from '../icons.jsx'

const ATTENTION = 'attention'

const byUrgency = (a, b) => severityRank(a.status) - severityRank(b.status)
  || String(a.invoice_no || '').localeCompare(String(b.invoice_no || ''), 'en', { numeric: true })

function matchesQuery(row, query) {
  const q = query.trim().toLowerCase()
  if (!q) return true
  return [row.invoice_no, row.supplier_name, row.supplier_gstin, row.suggested_gstin]
    .filter(Boolean).join(' ').toLowerCase().includes(q)
}

function RiskCell({ row }) {
  if (!isZero(row.itc_at_risk)) return <strong className="num">{formatINR(row.itc_at_risk)}</strong>
  if (!isZero(row.unclaimed_itc)) return <span className="num muted">{formatINR(row.unclaimed_itc)} unclaimed</span>
  return <span className="muted">None</span>
}

function Detail({ row, position, onClose, onPrev, onNext }) {
  const headingRef = useRef(null)
  useEffect(() => { headingRef.current?.focus() }, [row.id])
  useEffect(() => {
    const onKey = (e) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  const info = statusInfo(row.status)
  const gstinFixed = row.suggested_gstin && row.suggested_gstin !== row.supplier_gstin
  const inBooks = row.status !== 'MISSING_IN_BOOKS'

  // Rendered at the end of <body>, so no animated or transformed parent can trap the fixed panel.
  return createPortal(
    <>
      <div className="drawer-backdrop" onClick={onClose} aria-hidden="true" />
      <aside className="drawer" role="dialog" aria-modal="true" aria-labelledby="detail-title">
        <div className="drawer-bar">
          <span className="muted small">{position}</span>
          <div className="drawer-nav">
            <button type="button" className="icon-btn" onClick={onPrev} disabled={!onPrev} aria-label="Previous invoice">
              <IconArrowLeft size={18} />
            </button>
            <button type="button" className="icon-btn" onClick={onNext} disabled={!onNext} aria-label="Next invoice">
              <IconArrowRight size={18} />
            </button>
            <button type="button" className="icon-btn" onClick={onClose} aria-label="Close invoice details">
              <IconX size={18} />
            </button>
          </div>
        </div>

        <div className="drawer-body">
          <p className="eyebrow">{inBooks ? 'Invoice' : 'Invoice found only in GSTR-2B'}</p>
          <h2 id="detail-title" ref={headingRef} tabIndex={-1} className="drawer-title mono">
            {row.invoice_no || 'No invoice number'}
          </h2>
          <Supplier name={row.supplier_name} gstin={row.supplier_gstin} compare={gstinFixed ? row.suggested_gstin : null} size="lg" />

          <div className={`verdict verdict-${info.tone}`}>
            <StatusChip status={row.status} />
            <p className="verdict-meaning"><Tidy>{info.meaning}</Tidy></p>
            {info.action && <p><strong>What to do:</strong> <Tidy>{info.action}</Tidy></p>}
            {info.owner && <p><strong>Who needs to act:</strong> {info.owner}</p>}
          </div>

          <dl className="facts">
            <div><dt>Invoice date</dt><dd>{formatDate(row.invoice_date)}</dd></div>
            <div><dt><Term id="taxable" /></dt><dd className="num">{formatINR(row.taxable_value)}</dd></div>
            <div>
              <dt><Term id="gstAmount">{inBooks ? 'GST charged' : 'GST in GSTR-2B'}</Term></dt>
              <dd className="num">{formatINR(row.total_tax)}</dd>
            </div>
            <div className="fact-strong">
              <dt><Term id="itcAtRisk" /></dt>
              <dd className="num">{isZero(row.itc_at_risk) ? 'None' : formatINR(row.itc_at_risk)}</dd>
            </div>
            {!isZero(row.unclaimed_itc) && (
              <div className="fact-strong">
                <dt><Term id="unclaimed" /></dt>
                <dd className="num">{formatINR(row.unclaimed_itc)}</dd>
              </div>
            )}
          </dl>

          {gstinFixed && (
            <section className="gstin-compare" aria-labelledby="gstin-check-title">
              <h3 id="gstin-check-title">GST number check</h3>
              <div className="gstin-compare-row">
                <span className="gstin-compare-label">On the invoice</span>
                <Gstin value={row.supplier_gstin} compare={row.suggested_gstin} showState={false} large />
              </div>
              <div className="gstin-compare-row">
                <span className="gstin-compare-label">In GSTR-2B</span>
                <Gstin value={row.suggested_gstin} large />
              </div>
              <p className="small muted">
                The highlighted character is different. The number in GSTR-2B is the one registered on the GST portal.
              </p>
            </section>
          )}

          {row.explanation && (
            <section className="ai-card" aria-label="Plain-English explanation">
              <AiBadge>In plain English</AiBadge>
              <p><Tidy>{readable(row.explanation)}</Tidy></p>
              <p className="ai-card-note">
                Written by the AI engine from the facts the code found, then checked: if it mentions an amount that
                is not in those facts, a standard explanation is shown instead.
              </p>
            </section>
          )}

          {row.issues.length > 0 && (
            <section className="checks" aria-labelledby="checks-title">
              <h3 id="checks-title">What the checks found</h3>
              <ul>
                {row.issues.map((issue, i) => (
                  <li key={i}>
                    <StatusChip status={issue.code} />
                    <p><Tidy>{readable(issue.message)}</Tidy></p>
                  </li>
                ))}
              </ul>
            </section>
          )}

          {row.status === 'MATCHED' && (
            <p className="all-clear">
              <IconCheck size={18} />
              Every check passed: a valid GST number, correct tax maths, the right type of tax, and the same
              amounts and date in GSTR-2B.
            </p>
          )}
        </div>
      </aside>
    </>,
    document.body,
  )
}

export default function Results() {
  const { run } = useOutletContext()
  useDocumentTitle(`Results · ${formatPeriod(run.period)}`)
  const { data: rows, error, loading, reload } = useAsync(() => api.getResults(run.id), [run.id, run.status])
  const [params, setParams] = useSearchParams()
  const [query, setQuery] = useState('')
  const [selectedId, setSelectedId] = useState(null)
  const lastTrigger = useRef(null)
  const filter = params.get('status') || 'ALL'

  const sorted = useMemo(() => [...(rows || [])].sort(byUrgency), [rows])
  const counts = useMemo(() => {
    const c = {}
    for (const r of sorted) c[r.status] = (c[r.status] || 0) + 1
    return c
  }, [sorted])

  useEffect(() => {
    if (selectedId === null) return undefined
    document.body.classList.add('drawer-open')
    return () => document.body.classList.remove('drawer-open')
  }, [selectedId])

  if (run.status === 'AWAITING_REVIEW') {
    return (
      <div className="page card">
        <EmptyState
          icon={IconClock}
          title="Check the invoices first"
          action={<Link className="btn btn-primary" to={`/runs/${run.id}/review`}>Check invoices <IconArrowRight size={16} /></Link>}
        >
          Results appear after you continue. Matching has not started.
        </EmptyState>
      </div>
    )
  }
  if (loading && !rows) return <Loading label="Loading results…" />
  if (error && !rows) return <ErrorBox error={error} onRetry={reload} title="Couldn't load the results" />

  if (!sorted.length) {
    return (
      <div className="page card">
        {ACTIVE_RUN.has(run.status)
          ? <EmptyState icon={IconClock} title="Results are on their way">They appear here as soon as the agent finishes checking your invoices.</EmptyState>
          : <EmptyState title="No results for this reconciliation">There were no invoices to check.</EmptyState>}
      </div>
    )
  }

  const matched = counts.MATCHED || 0
  const attention = sorted.length - matched
  const filters = [
    { value: 'ALL', label: 'All', count: sorted.length },
    ...(attention && matched ? [{ value: ATTENTION, label: 'Needs attention', count: attention }] : []),
    ...Object.keys(counts).map((code) => ({ value: code, label: statusInfo(code).label, count: counts[code], code })),
  ]
  const byFilter = (r) => filter === 'ALL' || (filter === ATTENTION ? r.status !== 'MATCHED' : r.status === filter)
  const visible = sorted.filter((r) => byFilter(r) && matchesQuery(r, query))
  const selected = sorted.find((r) => r.id === selectedId) || null
  const index = selected ? visible.findIndex((r) => r.id === selected.id) : -1

  function setFilter(value) {
    setParams(value === 'ALL' ? {} : { status: value }, { replace: true })
  }
  function open(id, trigger) {
    lastTrigger.current = trigger || document.activeElement
    setSelectedId(id)
  }
  function close() {
    setSelectedId(null)
    requestAnimationFrame(() => lastTrigger.current?.focus?.())
  }

  return (
    <div className="page">
      <section className="card" aria-labelledby="results-title">
        <div className="card-head">
          <div>
            <h2 id="results-title">Invoice results</h2>
            <p className="muted">
              {plural(sorted.length, 'invoice')} checked · <strong>{attention} need attention</strong> · {matched} matched.
              Most urgent first. Select an invoice to see what is wrong, why it matters and what to do.
            </p>
          </div>
        </div>

        <div className="toolbar">
          <div className="filter-pills" role="group" aria-label="Show invoices by result">
            {filters.map((f) => (
              <button
                key={f.value} type="button" className={`pill${f.code ? ` pill-${statusInfo(f.code).tone}` : ''}`}
                aria-pressed={filter === f.value} onClick={() => setFilter(f.value)}
              >
                {f.code && <span className="pill-dot" aria-hidden="true" />}
                {f.label}
                <span className="pill-count">{f.count}</span>
              </button>
            ))}
          </div>
          <label className="search">
            <IconSearch size={18} />
            <span className="sr-only">Search invoices</span>
            <input
              type="search" value={query} onChange={(e) => setQuery(e.target.value)}
              placeholder="Search invoice no., supplier or GSTIN"
            />
          </label>
        </div>

        {!visible.length ? (
          <EmptyState
            icon={IconSearch} title="No invoices match"
            action={<button type="button" className="btn" onClick={() => { setQuery(''); setFilter('ALL') }}>Show all invoices</button>}
          >
            Try another search, or clear the filter.
          </EmptyState>
        ) : (
          <>
            <div className="table-wrap results-table-wrap">
              <table className="table results-table">
                <caption className="sr-only">Invoices and what the checks found, most urgent first</caption>
                <thead>
                  <tr>
                    <th scope="col">Invoice</th>
                    <th scope="col">Supplier and GSTIN</th>
                    <th scope="col">Date</th>
                    <th scope="col" className="right"><Term id="taxable" /></th>
                    <th scope="col" className="right"><Term id="gstAmount" /></th>
                    <th scope="col">Result</th>
                    <th scope="col" className="right"><Term id="itcAtRisk" /></th>
                  </tr>
                </thead>
                <tbody>
                  {visible.map((r) => (
                    <tr key={r.id} className={r.id === selectedId ? 'is-selected' : ''} onClick={(e) => open(r.id, e.currentTarget.querySelector('.row-btn'))}>
                      <td>
                        <button type="button" className="row-btn mono" onClick={(e) => { e.stopPropagation(); open(r.id, e.currentTarget) }}>
                          {r.invoice_no || 'No number'}
                          <span className="sr-only">, view details</span>
                        </button>
                      </td>
                      <td><Supplier name={r.supplier_name} gstin={r.supplier_gstin} compare={r.suggested_gstin} /></td>
                      <td className="nowrap">{formatDate(r.invoice_date)}</td>
                      <td className="right num">{formatINR(r.taxable_value)}</td>
                      <td className="right num">{formatINR(r.total_tax)}</td>
                      <td><StatusChip status={r.status} /></td>
                      <td className="right"><RiskCell row={r} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <ul className="result-cards" aria-label="Invoices">
              {visible.map((r) => (
                <li key={r.id}>
                  <button type="button" className={`result-card${r.id === selectedId ? ' is-selected' : ''}`} onClick={(e) => open(r.id, e.currentTarget)}>
                    <span className="result-card-top">
                      <span className="mono strong">{r.invoice_no || 'No number'}</span>
                      <StatusChip status={r.status} />
                    </span>
                    <span className="result-card-supplier">{r.supplier_name || 'Unknown supplier'}</span>
                    <span className="result-card-meta">
                      {formatDate(r.invoice_date)} · GST {formatINR(r.total_tax)}
                    </span>
                    <span className="result-card-risk">
                      Credit at risk: <RiskCell row={r} />
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </>
        )}
      </section>

      {selected && (
        <Detail
          row={selected}
          position={index >= 0 ? `${index + 1} of ${visible.length}` : 'Not in the current filter'}
          onClose={close}
          onPrev={index > 0 ? () => setSelectedId(visible[index - 1].id) : null}
          onNext={index >= 0 && index < visible.length - 1 ? () => setSelectedId(visible[index + 1].id) : null}
        />
      )}
    </div>
  )
}
