import { Link, useOutletContext } from 'react-router-dom'
import { Bar, BarChart, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { api } from '../api.js'
import {
  EmptyState, ErrorBox, Gstin, Loading, Meter, Notice, StatCard, StatusChip, Supplier, Term, Tidy,
} from '../components.jsx'
import { formatDateTime, formatINR, formatPeriod, isZero, shortId } from '../format.js'
import { ACTIVE_RUN, severityRank, stateOf, statusInfo } from '../glossary.js'
import { useAsync, useDocumentTitle } from '../hooks.js'
import {
  IconAlert, IconArrowRight, IconCheck, IconClock, IconData, IconDownload, IconFile, IconMail, IconPrinter,
  IconShield,
} from '../icons.jsx'

const ROW_HEIGHT = 46

function RiskTooltip({ active, payload }) {
  if (!active || !payload?.length) return null
  const d = payload[0].payload
  const state = stateOf(d.supplier_gstin)
  return (
    <div className="chart-tooltip">
      <span className="chart-tooltip-label">Credit at risk</span>
      <strong>{formatINR(d.itc_at_risk)}</strong>
      <span>{d.supplier_name}</span>
      {d.supplier_gstin && <span className="mono small">{d.supplier_gstin}{state ? ` · ${state}` : ''}</span>}
    </div>
  )
}

// One series (credit at risk), so one colour and no legend. Values sit at the bar ends;
// the table under the chart is its table view.
function SupplierRiskChart({ suppliers }) {
  const data = suppliers.map((s) => ({ ...s, value: Number(s.itc_at_risk) }))
  return (
    <div className="risk-chart" style={{ height: data.length * ROW_HEIGHT + 16 }}>
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} layout="vertical" margin={{ top: 8, right: 104, bottom: 8, left: 4 }}>
          <XAxis type="number" hide domain={[0, 'dataMax']} />
          <YAxis type="category" dataKey="supplier_name" width={150} tickLine={false} />
          <Tooltip content={<RiskTooltip />} isAnimationActive={false} />
          <Bar dataKey="value" barSize={20} radius={[0, 4, 4, 0]} isAnimationActive={false}>
            <LabelList dataKey="value" position="right" offset={10} formatter={formatINR} className="chart-value" fill="currentColor" />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

function Summary({ report }) {
  const books = report.itc_in_books
  const safe = report.safe_to_claim
  const risk = report.itc_at_risk
  if (isZero(books)) {
    return <p className="statement-lead">There is no GST credit in your books for this month.</p>
  }
  return (
    <>
      <p className="statement-lead">
        {isZero(risk) ? (
          <>All <strong>{formatINR(books)}</strong> of GST credit in your books is safe to claim.</>
        ) : (
          <>
            Of <strong>{formatINR(books)}</strong> GST credit in your books, <strong>{formatINR(safe)}</strong> is
            safe to claim now, and <strong>{formatINR(risk)}</strong> should be held back until the problems below are fixed.
          </>
        )}
      </p>
      <div className="meter-block">
        <div className="meter-labels">
          <span><IconCheck size={16} /> Safe to claim <strong className="num">{formatINR(safe)}</strong></span>
          {!isZero(risk) && <span><IconAlert size={16} /> On hold <strong className="num">{formatINR(risk)}</strong></span>}
        </div>
        <Meter
          fraction={Number(safe) / Number(books)} tone="good"
          label={`${formatINR(safe)} of ${formatINR(books)} is safe to claim`}
        />
      </div>
    </>
  )
}

export default function Report() {
  const { run } = useOutletContext()
  useDocumentTitle(`Report · ${formatPeriod(run.period)}`)
  const { data: report, error, loading, reload } = useAsync(() => api.getReport(run.id), [run.id, run.status])

  if (run.status === 'AWAITING_REVIEW') {
    return (
      <div className="page card">
        <EmptyState
          icon={IconClock}
          title="Check the invoices first"
          action={<Link className="btn btn-primary" to={`/runs/${run.id}/review`}>Check invoices <IconArrowRight size={16} /></Link>}
        >
          The report is ready after matching finishes and you approve the supplier emails.
        </EmptyState>
      </div>
    )
  }
  if (ACTIVE_RUN.has(run.status)) {
    return (
      <div className="page card">
        <EmptyState icon={IconClock} title="The report is on its way">
          It is ready as soon as the agent finishes checking your invoices.
        </EmptyState>
      </div>
    )
  }
  if (loading && !report) return <Loading label="Loading the report…" />
  if (error && !report) return <ErrorBox error={error} onRetry={reload} title="Couldn't load the report" />

  const suppliers = report.at_risk_by_supplier
  const riskByStatus = Object.entries(report.at_risk_by_status).sort(([a], [b]) => severityRank(a) - severityRank(b))
  const countsByStatus = Object.entries(report.counts_by_status).sort(([a], [b]) => severityRank(a) - severityRank(b))

  return (
    <div className="page report">
      <p className="print-only print-title">
        GST Recon AI · Tax credit report · {formatPeriod(report.period)} · Reference {shortId(run.id)} · Printed {formatDateTime(new Date().toISOString())}
      </p>

      {run.status === 'AWAITING_APPROVAL' && (
        <Notice
          tone="warning" icon={IconMail} title="Waiting for your email approvals"
          action={<Link className="btn btn-primary" to={`/runs/${run.id}/emails`}>Review emails <IconArrowRight size={16} /></Link>}
        >
          These figures will not change. Approve the supplier emails to complete the reconciliation.
        </Notice>
      )}

      <section className="card statement" aria-labelledby="statement-title">
        <div className="statement-head">
          <div>
            <p className="eyebrow">Statement · {formatPeriod(report.period)}</p>
            <h2 id="statement-title" className="display-sm">Tax credit report</h2>
          </div>
          <div className="btn-row no-print">
            <a className="btn" href={api.csvUrl(run.id)} download>
              <IconDownload size={16} /> Download CSV
            </a>
            <button type="button" className="btn" onClick={() => window.print()}>
              <IconPrinter size={16} /> Print or save as PDF
            </button>
          </div>
        </div>

        <Summary report={report} />

        <div className="stats">
          <StatCard
            icon={IconFile} label={<Term id="itcInBooks" />} value={formatINR(report.itc_in_books)}
            hint="GST on all the invoices you uploaded"
          />
          <StatCard
            icon={IconShield} tone="good" label={<Term id="safeToClaim" />} value={formatINR(report.safe_to_claim)}
            hint="Matched with GSTR-2B and passed every check"
          />
          <StatCard
            icon={IconAlert} tone="critical" label={<Term id="itcAtRisk" />} value={formatINR(report.itc_at_risk)}
            hint="Hold back until the supplier fixes it"
          />
          <StatCard
            icon={IconData} tone="neutral" label={<Term id="unclaimed" />} value={formatINR(report.unclaimed_itc)}
            hint="In GSTR-2B but missing from your books"
          />
        </div>
      </section>

      <section className="card" aria-labelledby="by-supplier-title">
        <div className="card-head">
          <div>
            <h2 id="by-supplier-title">Credit at risk, by supplier</h2>
            <p className="muted">Who needs to fix something, and how much credit waits on them.</p>
          </div>
        </div>
        {suppliers.length ? (
          <>
            <SupplierRiskChart suppliers={suppliers} />
            <div className="table-wrap">
              <table className="table supplier-table">
                <caption className="sr-only">Credit at risk by supplier</caption>
                <thead>
                  <tr>
                    <th scope="col">Supplier</th>
                    <th scope="col" className="hide-sm"><Term id="gstin" /> and state</th>
                    <th scope="col" className="right"><Term id="itcAtRisk" /></th>
                  </tr>
                </thead>
                <tbody>
                  {suppliers.map((s) => (
                    <tr key={s.supplier_gstin || s.supplier_name}>
                      {/* Wide screens give the GSTIN its own column; phones show it under the name. */}
                      <td><Supplier name={s.supplier_name} gstin={s.supplier_gstin} /></td>
                      <td className="hide-sm"><Gstin value={s.supplier_gstin} /></td>
                      <td className="right num strong">{formatINR(s.itc_at_risk)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        ) : (
          <EmptyState icon={IconCheck} title="Nothing is at risk">No supplier needs to fix anything this month.</EmptyState>
        )}
      </section>

      <div className="two-col">
        <section className="card" aria-labelledby="by-problem-title">
          <h2 id="by-problem-title">Credit at risk, by problem</h2>
          {riskByStatus.length ? (
            <ul className="problem-list">
              {riskByStatus.map(([status, amount]) => (
                <li key={status}>
                  <div className="problem-top">
                    <StatusChip status={status} />
                    <strong className="num">{formatINR(amount)}</strong>
                  </div>
                  <p><Tidy>{statusInfo(status).meaning}</Tidy></p>
                </li>
              ))}
            </ul>
          ) : <p className="muted">Nothing is at risk.</p>}
        </section>

        <section className="card" aria-labelledby="by-result-title">
          <h2 id="by-result-title">Invoices, by result</h2>
          <table className="table">
            <caption className="sr-only">Number of invoices for each result</caption>
            <thead>
              <tr>
                <th scope="col">Result</th>
                <th scope="col" className="hide-sm">Credit</th>
                <th scope="col" className="right">Invoices</th>
              </tr>
            </thead>
            <tbody>
              {countsByStatus.map(([status, n]) => (
                <tr key={status}>
                  <td>
                    <StatusChip status={status} />
                    {/* On phones the credit column folds in under the chip. */}
                    <span className="cell-note show-sm">{statusInfo(status).credit || '—'}</span>
                  </td>
                  <td className="muted hide-sm">{statusInfo(status).credit || '—'}</td>
                  <td className="right num strong">{n}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <Link className="btn btn-link" to={`/runs/${run.id}/results`}>See every invoice <IconArrowRight size={16} /></Link>
        </section>
      </div>

      <Notice tone="info" icon={IconShield} title="How these numbers are made">
        Every amount on this page was calculated by code from your invoices and GSTR-2B, using exact decimal maths.
        The AI did not calculate any number. Reference {shortId(run.id)}.
      </Notice>
    </div>
  )
}
