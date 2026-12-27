import { Link } from 'react-router-dom'
import { HowItWorks, Notice, StatusChip, Tidy } from '../components.jsx'
import { GLOSSARY, GSTIN_PARTS, STATUS_INFO, severityRank } from '../glossary.js'
import { useDocumentTitle } from '../hooks.js'
import { IconArrowRight, IconInfo, IconShield, IconSparkle, IconUpload } from '../icons.jsx'

const EXAMPLE_GSTIN = '20AACCK5678E1ZQ'

const SECTIONS = [
  ['how', 'How it works'],
  ['gstin', 'Reading a GSTIN'],
  ['results', 'What each result means'],
  ['words', 'Words explained'],
  ['roles', 'Who does what'],
]

function GstinAnatomy() {
  return (
    <div className="anatomy" role="group" aria-label={`Example GSTIN ${EXAMPLE_GSTIN}, split into its parts`}>
      {GSTIN_PARTS.map((part) => (
        <div key={part.start} className="anatomy-part">
          <span className="anatomy-chars mono">{EXAMPLE_GSTIN.slice(part.start, part.end)}</span>
          <span className="anatomy-name">{part.name}</span>
          <span className="anatomy-text">{part.start === 0 ? `${part.text} 20 is Jharkhand.` : part.text}</span>
        </div>
      ))}
    </div>
  )
}

const ROLES = [
  {
    Icon: IconSparkle, who: 'AI', ai: true,
    does: ['Reads each invoice PDF', 'Explains every problem in plain English', 'Drafts the emails to suppliers'],
  },
  {
    Icon: IconShield, who: 'Code',
    does: ['Checks each GST number', 'Checks the tax maths and the type of tax', 'Matches invoices with GSTR-2B', 'Calculates every amount and total'],
  },
  {
    Icon: IconUpload, who: 'You',
    does: ['Upload the files and set your GSTIN if needed', 'Check the invoice fields before matching', 'Review the results', 'Edit and approve each email', 'Send the emails yourself and decide what to claim'],
  },
]

export default function Guide() {
  useDocumentTitle('Guide')
  const statuses = Object.entries(STATUS_INFO).sort(([a], [b]) => severityRank(a) - severityRank(b))

  return (
    <div className="page guide">
      <header className="guide-head">
        <p className="eyebrow">Guide</p>
        <h1 className="display">GST reconciliation in plain English</h1>
        <p className="lead-dark">
          This tool compares your purchase invoices with GSTR-2B, the government's monthly record of what your
          suppliers reported, so you know which tax credit you can safely claim. No finance background needed.
        </p>
        <nav className="toc" aria-label="On this page">
          {SECTIONS.map(([id, label]) => <a key={id} href={`#${id}`}>{label}</a>)}
        </nav>
      </header>

      <section id="how" className="section" aria-labelledby="how-h">
        <h2 id="how-h" className="display-sm">How it works</h2>
        <HowItWorks />
      </section>

      <section id="gstin" className="card" aria-labelledby="gstin-h">
        <h2 id="gstin-h">Reading a GSTIN</h2>
        <p className="muted">
          Every GST-registered business has a 15-character GSTIN. It looks random, but each part means something.
          This app spaces it into its parts and names the state, so it is easier to read and compare.
        </p>
        <GstinAnatomy />
        <p className="small muted">
          The check character is worked out from the other 14. If one character is typed wrongly, the check fails,
          and the app shows the result as Invalid GSTIN, highlighting the character that differs from GSTR-2B.
        </p>
      </section>

      <section id="results" className="card" aria-labelledby="results-h">
        <h2 id="results-h">What each result means</h2>
        <p className="muted">Most urgent first. Each invoice gets exactly one result.</p>
        <div className="table-wrap guide-table-wrap">
          <table className="table guide-table">
            <caption className="sr-only">Results, what they mean and what to do</caption>
            <thead>
              <tr><th scope="col">Result</th><th scope="col">What it means</th><th scope="col">What to do</th><th scope="col">Tax credit</th></tr>
            </thead>
            <tbody>
              {statuses.map(([code, info]) => (
                <tr key={code}>
                  <td><StatusChip status={code} /></td>
                  <td><Tidy>{info.meaning}</Tidy></td>
                  <td>
                    <Tidy>{info.action}</Tidy>
                    {info.owner && <span className="cell-note guide-owner">Who acts: {info.owner}</span>}
                  </td>
                  <td className="nowrap">{info.credit}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {/* Phones and narrow tablets get the same facts as stacked cards instead of a wide table. */}
        <ul className="guide-cards">
          {statuses.map(([code, info]) => (
            <li key={code}>
              <StatusChip status={code} />
              <p><Tidy>{info.meaning}</Tidy></p>
              <dl>
                <div><dt>What to do</dt><dd><Tidy>{info.action}</Tidy></dd></div>
                {info.owner && <div><dt>Who acts</dt><dd>{info.owner}</dd></div>}
                <div><dt>Tax credit</dt><dd>{info.credit}</dd></div>
              </dl>
            </li>
          ))}
        </ul>
      </section>

      <section id="words" className="card" aria-labelledby="words-h">
        <h2 id="words-h">Words explained</h2>
        <p className="muted">In the app, words with a dotted underline show this explanation when you point at or tap them.</p>
        <dl className="glossary">
          {Object.entries(GLOSSARY).map(([id, entry]) => (
            <div key={id} className="glossary-item">
              <dt>{entry.term}{entry.full && <span className="glossary-full">{entry.full}</span>}</dt>
              <dd><Tidy>{entry.text}</Tidy></dd>
            </div>
          ))}
        </dl>
      </section>

      <section id="roles" className="section" aria-labelledby="roles-h">
        <h2 id="roles-h" className="display-sm">Who does what</h2>
        <div className="roles">
          {ROLES.map(({ Icon, who, does, ai }) => (
            <div key={who} className={`card role${ai ? ' role-ai' : ''}`}>
              <span className="role-icon"><Icon size={22} /></span>
              <h3>{who}</h3>
              <ul>{does.map((d) => <li key={d}>{d}</li>)}</ul>
            </div>
          ))}
        </div>
      </section>

      <Notice tone="info" icon={IconInfo} title="Good to know">
        To read invoices and write explanations, invoice details are sent to the AI engine (Groq in the online demo).
        Emails are never sent from this app. This is a learning project, not tax or legal advice: always check on the
        GST portal or with your tax adviser before you file.
      </Notice>

      <div className="guide-cta">
        <Link className="btn btn-primary btn-lg" to="/">Start a reconciliation <IconArrowRight size={18} /></Link>
      </div>
    </div>
  )
}
