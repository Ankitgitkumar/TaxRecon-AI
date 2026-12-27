import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../api.js'
import { EmptyState, ErrorBox, HowItWorks, Loading, StatusChip, Term } from '../components.jsx'
import { formatBytes, formatDateTime, formatPeriod, plural, shortId, timeAgo } from '../format.js'
import { useAsync, useDocumentTitle } from '../hooks.js'
import {
  IconAlert, IconArrowRight, IconCheck, IconChevronDown, IconChevronRight, IconClock, IconData, IconFile,
  IconInfo, IconMail, IconShield, IconSparkle, IconSpinner, IconX,
} from '../icons.jsx'

const MAX_PDF_BYTES = 10 * 1024 * 1024
const fileKey = (f) => `${f.name}:${f.size}`

function DropZone({ id, title, description, accept, extension, multiple, files, onAdd, onRemove, Icon }) {
  const [over, setOver] = useState(false)
  const [rejected, setRejected] = useState([])

  function take(list) {
    const all = Array.from(list || [])
    const good = all.filter((f) => f.name.toLowerCase().endsWith(extension))
    setRejected(all.filter((f) => !good.includes(f)).map((f) => f.name))
    if (good.length) onAdd(multiple ? good : [good[0]])
  }

  return (
    <div
      className={`dropzone${over ? ' is-over' : ''}${files.length ? ' has-files' : ''}`}
      onDragOver={(e) => { e.preventDefault(); setOver(true) }}
      onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) setOver(false) }}
      onDrop={(e) => { e.preventDefault(); setOver(false); take(e.dataTransfer.files) }}
    >
      <input
        id={id} className="sr-only" type="file" accept={accept} multiple={multiple}
        onChange={(e) => { take(e.target.files); e.target.value = '' }}
      />
      <label htmlFor={id} className="dropzone-target">
        <span className="dropzone-icon"><Icon size={24} /></span>
        <span className="dropzone-title">{title}</span>
        <span className="dropzone-hint">{description}</span>
        <span className="dropzone-cta">
          Drop {multiple ? 'files' : 'the file'} here or <span className="link-like">browse</span>
        </span>
      </label>
      {rejected.length > 0 && (
        <p className="field-error" role="alert">
          <IconAlert size={16} /> Skipped {rejected.join(', ')}. Only {extension} files go here.
        </p>
      )}
      {files.length > 0 && (
        <ul className="file-list" aria-label={`${title}: selected files`}>
          {files.map((f) => (
            <li key={fileKey(f)} className={f.size > MAX_PDF_BYTES ? 'is-too-big' : ''}>
              <IconFile size={16} />
              <span className="file-name" title={f.name}>{f.name}</span>
              <span className="file-size">{f.size > MAX_PDF_BYTES ? 'Over 10 MB' : formatBytes(f.size)}</span>
              <button type="button" className="icon-btn" onClick={() => onRemove(f)} aria-label={`Remove ${f.name}`}>
                <IconX size={16} />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function RecentRuns() {
  const { data: runs, error, loading, reload } = useAsync(() => api.listRuns(), [])
  const [showAll, setShowAll] = useState(false)

  if (loading && !runs) return <Loading label="Loading recent reconciliations…" lines={2} />
  if (error) return <ErrorBox error={error} onRetry={reload} title="Couldn't load recent reconciliations" />
  if (!runs.length) {
    return (
      <EmptyState icon={IconClock} title="No reconciliations yet">
        Start one above, or try the sample data to see how it works.
      </EmptyState>
    )
  }
  const shown = showAll ? runs : runs.slice(0, 6)
  return (
    <>
      <ul className="run-list">
        {shown.map((run) => (
          <li key={run.id}>
            <Link to={`/runs/${run.id}`} className="run-row">
              <span className="run-row-icon" aria-hidden="true"><IconFile size={18} /></span>
              <span className="run-row-main">
                <span className="run-row-title">{formatPeriod(run.period)}</span>
                <span className="run-row-meta">
                  Started {formatDateTime(run.created_at)} · {timeAgo(run.created_at)} · Ref {shortId(run.id)}
                </span>
              </span>
              <StatusChip status={run.status} />
              <IconChevronRight size={18} className="run-row-arrow" />
            </Link>
          </li>
        ))}
      </ul>
      {runs.length > 6 && (
        <button type="button" className="btn btn-link" onClick={() => setShowAll((v) => !v)}>
          {showAll ? 'Show fewer' : `Show all ${runs.length}`}
        </button>
      )}
    </>
  )
}

// A decorative preview of the report, using the sample month's real figures.
function HeroArt() {
  return (
    <div className="hero-art" aria-hidden="true">
      <svg className="rosette" viewBox="0 0 400 400">
        {Array.from({ length: 24 }, (_, i) => (
          <ellipse key={i} cx="200" cy="200" rx="190" ry="64" transform={`rotate(${i * 7.5} 200 200)`} />
        ))}
      </svg>
      <div className="mock-card">
        <div className="mock-head">
          <span>Example · November 2026</span>
          <span className="mock-chip"><IconCheck size={12} /> Report ready</span>
        </div>
        <div className="mock-label">Safe to claim</div>
        <div className="mock-amount">₹11,250.00</div>
        <div className="mock-meter"><span style={{ width: '69%' }} /></div>
        <div className="mock-rows">
          <div><span>Credit in your books</span><b>₹16,290.00</b></div>
          <div><span>On hold until fixed</span><b>₹5,040.00</b></div>
        </div>
      </div>
      <div className="mock-ai">
        <IconSparkle size={16} />
        <span>Patel Plastics charged ₹60 less tax than 18% requires. Ask them for a corrected invoice.</span>
      </div>
    </div>
  )
}

export default function Upload() {
  useDocumentTitle('Reconcile GST purchase invoices')
  const navigate = useNavigate()
  const [pdfs, setPdfs] = useState([])
  const [gstr2b, setGstr2b] = useState([])
  const [buyerGstin, setBuyerGstin] = useState('')
  const [buyerState, setBuyerState] = useState('')
  const [busy, setBusy] = useState(null)
  const [error, setError] = useState(null)

  const tooBig = pdfs.filter((f) => f.size > MAX_PDF_BYTES)
  const ready = pdfs.length > 0 && gstr2b.length === 1 && tooBig.length === 0
  let status = `Ready: ${plural(pdfs.length, 'invoice PDF')} and the GSTR-2B file.`
  if (!pdfs.length && !gstr2b.length) status = 'Add your invoice PDFs and the GSTR-2B file to start.'
  else if (!pdfs.length) status = 'Add at least one invoice PDF to start.'
  else if (!gstr2b.length) status = 'Add the GSTR-2B file to start.'
  else if (tooBig.length) status = `Remove ${plural(tooBig.length, 'file')} over 10 MB to start.`

  async function start(kind, createRun) {
    setBusy(kind)
    setError(null)
    try {
      const { run_id: runId } = await createRun()
      navigate(`/runs/${runId}/review`)
    } catch (err) {
      setError(err)
      setBusy(null)
    }
  }

  function submit(event) {
    event.preventDefault()
    if (!ready) return
    const form = new FormData()
    pdfs.forEach((file) => form.append('invoices', file))
    form.append('gstr2b', gstr2b[0])
    if (buyerGstin.trim()) form.append('buyer_gstin', buyerGstin.trim())
    if (buyerState.trim()) form.append('buyer_state_code', buyerState.trim())
    start('upload', () => api.createRun(form))
  }

  const runSample = () => start('sample', () => api.createSampleRun())

  function addPdfs(list) {
    setPdfs((prev) => {
      const seen = new Set(prev.map(fileKey))
      return [...prev, ...list.filter((f) => !seen.has(fileKey(f)))]
    })
  }

  return (
    <div className="page home">
      <section className="hero">
        <div className="hero-copy">
          <p className="eyebrow eyebrow-light">GST reconciliation, made clear</p>
          <h1 className="display">Know which GST credits are safe to claim, before you file.</h1>
          <p className="lead">
            Upload a month of purchase invoices and your <Term id="gstr2b" />. Every invoice is checked,
            each problem is explained in plain English, and emails to your suppliers are drafted for you.
          </p>
          <ul className="hero-points">
            <li><IconShield size={18} /> Every rupee is calculated by code, never guessed by AI</li>
            <li><IconSparkle size={18} /> AI reads the invoices and explains problems simply</li>
            <li><IconMail size={18} /> Nothing is emailed: you approve and send it yourself</li>
          </ul>
          <div className="hero-actions">
            <a href="#start" className="btn btn-gold btn-lg">Start a reconciliation <IconArrowRight size={18} /></a>
            <button type="button" className="btn btn-ghost-light btn-lg" onClick={runSample} disabled={!!busy}>
              {busy === 'sample' ? <><IconSpinner size={18} className="spin" /> Starting…</> : 'Try with sample data'}
            </button>
          </div>
        </div>
        <HeroArt />
      </section>

      <div className="home-grid" id="start">
        <section className="card upload-card" aria-labelledby="start-title">
          <div className="card-head">
            <div>
              <h2 id="start-title">Start a reconciliation</h2>
              <p className="muted">
                Use files for the same month. Invoice text is sent to the AI engine to be read; nothing is emailed to anyone.
              </p>
            </div>
          </div>
          <form onSubmit={submit} noValidate>
            <div className="dropzones">
              <DropZone
                id="invoice-pdfs" title="Purchase invoice PDFs" Icon={IconFile} accept=".pdf,application/pdf"
                extension=".pdf" multiple files={pdfs} onAdd={addPdfs}
                onRemove={(f) => setPdfs((prev) => prev.filter((p) => p !== f))}
                description="One invoice per PDF, up to 10 MB each. Text-based PDFs work best; scanned photos can't be read."
              />
              <DropZone
                id="gstr2b-json" title="GSTR-2B file (.json)" Icon={IconData} accept=".json,application/json"
                extension=".json" files={gstr2b} onAdd={(list) => setGstr2b(list.slice(0, 1))}
                onRemove={() => setGstr2b([])}
                description="The JSON file downloaded from the GST portal, for the same month as the invoices."
              />
            </div>

            <details className="help-details">
              <summary><IconChevronDown size={18} /> Buyer GSTIN and state (optional)</summary>
              <p className="muted small">
                Leave these blank to use the GSTIN in the GSTR-2B file. The state is the first two digits of that GSTIN,
                unless you type a state code here. It decides IGST versus CGST + SGST. Your name on supplier emails stays the default signature.
              </p>
              <div className="buyer-fields">
                <div className="field">
                  <label htmlFor="buyer-gstin">Buyer GSTIN</label>
                  <input
                    id="buyer-gstin" value={buyerGstin} maxLength={15} autoComplete="off" spellCheck={false}
                    onChange={(e) => setBuyerGstin(e.target.value.toUpperCase())}
                    placeholder="From the GSTR-2B file"
                  />
                </div>
                <div className="field">
                  <label htmlFor="buyer-state">State code</label>
                  <input
                    id="buyer-state" value={buyerState} maxLength={2} inputMode="numeric" autoComplete="off"
                    onChange={(e) => setBuyerState(e.target.value.replace(/\D/g, '').slice(0, 2))}
                    placeholder="20"
                  />
                </div>
              </div>
            </details>

            <details className="help-details">
              <summary><IconChevronDown size={18} /> Where do I get the GSTR-2B file?</summary>
              <ol>
                <li>Log in at <strong>gst.gov.in</strong>.</li>
                <li>Go to <strong>Services → Returns → Returns Dashboard</strong> and choose the year and month.</li>
                <li>In the <strong>GSTR-2B</strong> tile, choose to download it, and pick the <strong>JSON</strong> file.</li>
              </ol>
              <p className="muted small">Portal menus change from time to time. If a label differs, look for GSTR-2B under Returns.</p>
            </details>

            <div className="form-foot">
              <p className={`form-status${ready ? ' is-ready' : ''}`} aria-live="polite">
                {ready ? <IconCheck size={18} /> : <IconInfo size={18} />} {status}
              </p>
              <button type="submit" className="btn btn-primary btn-lg" disabled={!ready || !!busy}>
                {busy === 'upload'
                  ? <><IconSpinner size={18} className="spin" /> Uploading…</>
                  : <>Start reconciliation <IconArrowRight size={18} /></>}
              </button>
            </div>
            <ErrorBox error={error} title="We couldn't start the reconciliation" />
          </form>
        </section>

        <aside className="card sample-card" aria-labelledby="sample-title">
          <span className="sample-badge"><IconSparkle size={14} /> No files at hand?</span>
          <h2 id="sample-title">Try it with sample data</h2>
          <p>A ready-made month for Diamond Electronics, a small company in Jharkhand, so you can see every feature.</p>
          <dl className="sample-facts">
            <div><dt>Month</dt><dd>November 2026</dd></div>
            <div><dt>Invoices</dt><dd>11 PDFs</dd></div>
            <div><dt>Suppliers</dt><dd>6</dd></div>
          </dl>
          <p className="small muted">
            It includes common problems: a mistyped GST number, an invoice the supplier never reported,
            a tax calculation mistake, the wrong type of tax and more.
          </p>
          <button type="button" className="btn btn-primary btn-block" onClick={runSample} disabled={!!busy}>
            {busy === 'sample' ? <><IconSpinner size={18} className="spin" /> Starting…</> : <>Run the sample <IconArrowRight size={18} /></>}
          </button>
        </aside>
      </div>

      <section className="section" aria-labelledby="how-title">
        <div className="section-title">
          <p className="eyebrow">How it works</p>
          <h2 id="how-title" className="display-sm">Four clear steps, and you stay in control</h2>
        </div>
        <HowItWorks />
      </section>

      <section className="card" aria-labelledby="recent-title">
        <div className="card-head">
          <div>
            <h2 id="recent-title">Recent reconciliations</h2>
            <p className="muted small">Open one to see its progress, results, supplier emails and report.</p>
          </div>
        </div>
        <RecentRuns />
      </section>
    </div>
  )
}
