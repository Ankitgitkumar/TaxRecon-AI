import { useEffect, useState } from 'react'
import { Link, useNavigate, useOutletContext } from 'react-router-dom'
import { api } from '../api.js'
import { EmptyState, ErrorBox, Loading, Notice, StatusChip } from '../components.jsx'
import { formatPeriod, plural } from '../format.js'
import { ACTIVE_RUN } from '../glossary.js'
import { useAsync, useDocumentTitle } from '../hooks.js'
import { IconArrowRight, IconCheck, IconClock, IconFile, IconSpinner } from '../icons.jsx'

const FIELDS = [
  ['supplier_name', 'Supplier', 'text'],
  ['supplier_gstin', 'GSTIN', 'text'],
  ['invoice_no', 'Invoice no.', 'text'],
  ['invoice_date', 'Date', 'date'],
  ['taxable_value', 'Taxable value', 'money'],
  ['cgst', 'CGST', 'money'],
  ['sgst', 'SGST', 'money'],
  ['igst', 'IGST', 'money'],
  ['rate', 'Rate %', 'money'],
  ['total', 'Total', 'money'],
]

const moneyText = (value) => {
  if (value === null || value === undefined || value === '') return ''
  const n = Number(value)
  return Number.isFinite(n) ? n.toFixed(2) : String(value)
}

function draftFrom(invoice) {
  const draft = {}
  for (const [key, , kind] of FIELDS) {
    const value = invoice[key]
    draft[key] = kind === 'money' ? moneyText(value) : (value || '')
  }
  return draft
}

export default function Review() {
  const { run, reloadRun } = useOutletContext()
  useDocumentTitle(`Check invoices · ${formatPeriod(run.period)}`)
  const navigate = useNavigate()
  const invoices = useAsync(() => api.getInvoices(run.id), [run.id, run.status])
  const [drafts, setDrafts] = useState({})
  const [busy, setBusy] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    if (!invoices.data) return
    const next = {}
    for (const invoice of invoices.data) next[invoice.id] = draftFrom(invoice)
    setDrafts(next)
  }, [invoices.data])

  const editable = run.status === 'AWAITING_REVIEW'

  function setField(id, key, value) {
    setDrafts((prev) => ({ ...prev, [id]: { ...prev[id], [key]: value } }))
  }

  function blurMoney(id, key, value) {
    if (value === '') return
    const n = Number(value)
    if (Number.isFinite(n)) setField(id, key, n.toFixed(2))
  }

  async function saveRow(invoice) {
    await api.updateInvoice(run.id, invoice.id, drafts[invoice.id])
  }

  async function onSave(invoice) {
    setBusy(invoice.id)
    setError(null)
    try {
      await saveRow(invoice)
      await Promise.all([invoices.reload(), reloadRun()])
    } catch (err) {
      setError(err)
    } finally {
      setBusy(null)
    }
  }

  async function onContinue() {
    setBusy('continue')
    setError(null)
    try {
      for (const invoice of invoices.data || []) {
        await api.updateInvoice(run.id, invoice.id, drafts[invoice.id])
      }
      await api.continueRun(run.id)
      await reloadRun()
      navigate(`/runs/${run.id}/results`)
    } catch (err) {
      setError(err)
      setBusy(null)
    }
  }

  if (ACTIVE_RUN.has(run.status)) {
    return (
      <div className="page card">
        <EmptyState icon={IconClock} title="Reading your invoices">
          The fields appear here as soon as the AI finishes. Matching does not start until you continue.
        </EmptyState>
      </div>
    )
  }
  if (run.status === 'FAILED') {
    return (
      <ErrorBox error={new Error(run.error || 'The run stopped because of an error.')} title="This reconciliation could not finish" />
    )
  }
  if (invoices.loading && !invoices.data) return <Loading label="Loading invoices…" />
  if (invoices.error && !invoices.data) {
    return <ErrorBox error={invoices.error} onRetry={invoices.reload} title="Couldn't load the invoices" />
  }

  const rows = invoices.data || []
  const failed = rows.filter((row) => row.extraction_status === 'EXTRACTION_FAILED').length

  return (
    <div className="page">
      {editable ? (
        <Notice
          tone="warning" icon={IconFile} title="Check these fields before matching"
          action={(
            <button type="button" className="btn btn-primary" onClick={onContinue} disabled={!!busy || !rows.length}>
              {busy === 'continue'
                ? <><IconSpinner size={16} className="spin" /> Continuing…</>
                : <>Looks right. Continue <IconArrowRight size={16} /></>}
            </button>
          )}
        >
          Correct anything the AI misread. Amounts use two decimals. Matching, explanations and supplier emails start only after you continue.
          {failed > 0 && ` ${plural(failed, 'invoice')} still could not be read. Fill the fields to include them, or continue and they stay unchecked.`}
        </Notice>
      ) : (
        <Notice
          tone="good" icon={IconCheck} title="These fields are locked"
          action={<Link className="btn btn-primary" to={`/runs/${run.id}/results`}>See results <IconArrowRight size={16} /></Link>}
        >
          Matching has already started, so invoice fields can no longer be edited.
        </Notice>
      )}
      <ErrorBox error={error} title="That change could not be saved" />
      {!rows.length ? (
        <div className="card"><EmptyState title="No invoices on this reconciliation" /></div>
      ) : (
        <div className="table-wrap">
          <table className="table review-table">
            <thead>
              <tr>
                <th>File</th>
                {FIELDS.map(([key, label]) => <th key={key}>{label}</th>)}
                <th>Status</th>
                {editable && <th />}
              </tr>
            </thead>
            <tbody>
              {rows.map((invoice) => {
                const draft = drafts[invoice.id] || draftFrom(invoice)
                return (
                  <tr key={invoice.id}>
                    <td>
                      <span className="file-name" title={invoice.source_file}>{invoice.source_file}</span>
                      {invoice.extraction_error && <div className="muted small">{invoice.extraction_error}</div>}
                    </td>
                    {FIELDS.map(([key, label, kind]) => (
                      <td key={key}>
                        <input
                          className={`review-input${kind === 'money' ? ' num' : ''}`}
                          aria-label={`${invoice.source_file} ${label}`}
                          type={kind === 'date' ? 'date' : 'text'}
                          inputMode={kind === 'money' ? 'decimal' : undefined}
                          step={kind === 'money' ? '0.01' : undefined}
                          disabled={!editable || !!busy}
                          value={draft[key]}
                          onChange={(e) => setField(invoice.id, key, e.target.value)}
                          onBlur={kind === 'money' ? (e) => blurMoney(invoice.id, key, e.target.value) : undefined}
                        />
                      </td>
                    ))}
                    <td><StatusChip status={invoice.extraction_status} /></td>
                    {editable && (
                      <td>
                        <button type="button" className="btn btn-sm" disabled={!!busy} onClick={() => onSave(invoice)}>
                          {busy === invoice.id ? 'Saving…' : 'Save'}
                        </button>
                      </td>
                    )}
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
