# GST Reconciliation Agent

An AI agent that reconciles a month of purchase invoices with GSTR-2B, explains every mismatch using
GST rules, drafts supplier emails for a human to approve, and reports how much input tax credit (ITC) is at risk.

## The problem

Every month an Indian business must check its purchase invoices against **GSTR-2B**, the
auto-generated statement of what its suppliers reported to the GST portal. ITC can only be claimed on
invoices that appear in GSTR-2B with the right GSTIN, amounts, tax type and date
(Section 16(2)(aa) CGST Act). Doing this by hand means retyping PDFs, eyeballing hundreds of rows,
working out why each one differs, and writing to suppliers. Errors cost real money as lost ITC.

## The solution

1. Create an account and log in. Each reconciliation belongs to that user.
2. Upload the month's purchase invoice PDFs and the GSTR-2B JSON. Optionally override the buyer GSTIN and state code.
3. **AI extracts** the invoice fields from each PDF into a validated schema.
4. The run pauses at **AWAITING_REVIEW**. You correct supplier, GSTIN, date and amounts. Nothing is matched yet.
5. You continue. **Code validates** each invoice: the GSTIN checksum, the tax maths and the tax type (IGST vs CGST + SGST).
6. **Code matches** invoices with GSTR-2B rows: exact first, then fuzzy, then GSTIN-typo recovery.
7. Every invoice gets a **status** and an **ITC at risk** amount in ₹.
8. **AI explains** each mismatch in plain English, grounded in GST rule notes found by vector search (RAG).
9. **AI drafts** one email per supplier with problems.
10. **A human edits and approves** the drafts. The agent pauses until every email is approved. Nothing is ever sent.
11. The **report** shows ITC in books, at risk, safe to claim and unclaimed, by supplier and by status.

## Design rule: AI vs code

| The LLM does | Plain Python does (with `Decimal`) |
|---|---|
| Read invoice text into fields | GSTIN checksum, tax maths, tax type |
| Phrase explanations | Matching, statuses, priorities |
| Draft supplier emails | ITC at risk, totals, every ₹ figure |

- Every LLM JSON output is parsed into a Pydantic model. If validation fails, the agent retries once
  with the error, then marks the invoice `EXTRACTION_FAILED`.
- Explanations and emails get only the numbers our code computed. Output that mentions a ₹ amount
  not in those facts is rejected and replaced by a deterministic template.

## Architecture

```mermaid
flowchart LR
    UI[React + Vite UI] -->|/api| API[FastAPI]
    API -->|BackgroundTasks| G

    subgraph G[LangGraph agent - thread_id = run_id]
        direction LR
        E[extract] --> RV{{review<br/>interrupt}} --> V[validate_and_match] --> X[explain] --> D[draft_emails] --> H{{human_approval<br/>interrupt}} --> R[report]
    end

    E -->|PDF text| LLM[(LLM: Groq / Ollama / mock)]
    X --> LLM
    D --> LLM
    X -->|top-3 rules| RAG[(pgvector<br/>rule_chunks)]
    G <-->|every node reads/writes| DB[(PostgreSQL 16)]
    G <-->|checkpoints| CP[(PostgresSaver)]
```

### Statuses and ITC at risk

Priority when a matched invoice has several issues:
`INVALID_GSTIN > TAX_CALCULATION_ERROR > WRONG_TAX_TYPE > AMOUNT_MISMATCH > DATE_MISMATCH > MATCHED`.
`MISSING_IN_2B`, `MISSING_IN_BOOKS` and `EXTRACTION_FAILED` stand alone.

| Status | ITC at risk |
|---|---|
| `MISSING_IN_2B`, `INVALID_GSTIN`, `TAX_CALCULATION_ERROR`, `WRONG_TAX_TYPE` | full tax in books |
| `AMOUNT_MISMATCH` | max(0, books tax − 2B tax) |
| `DATE_MISMATCH`, `MATCHED` | 0 |
| `MISSING_IN_BOOKS` | 0 (reported as unclaimed ITC) |

## Tech stack

| Part | Tool | Why |
|---|---|---|
| API | FastAPI, Uvicorn, Pydantic v2 | Typed request/response models and automatic docs at `/docs` |
| Agent | LangGraph | Explicit graph, `interrupt` for human approval, checkpointing |
| Database | PostgreSQL 16 + pgvector, SQLAlchemy 2, psycopg 3 | One database for app data, vectors and agent checkpoints |
| PDFs | pdfplumber (read), reportlab (sample generation) | Reliable text extraction; deterministic test PDFs |
| Matching | pandas, RapidFuzz | Fast joins plus fuzzy invoice-number and GSTIN matching |
| LLM | `openai` SDK against Groq or Ollama | Free OpenAI-compatible endpoints; `mock` runs fully offline |
| Embeddings | sentence-transformers `BAAI/bge-small-en-v1.5` | Small, free, local 384-dimension embeddings |
| Frontend | React + Vite, recharts, react-router | Simple SPA with a chart for ITC at risk |
| Packaging | Docker Compose, GitHub Actions | One-command run and CI with a real Postgres |

## How to run

### Option 1: Docker (one command)

```powershell
docker compose up --build
```

Open http://localhost:3000, create an account, and click **Try with sample data**. The API is at http://localhost:8000/docs.
Without a `backend/.env` the stack runs in `mock` mode (no API key needed). The session is an httpOnly cookie named `gst_session`.

To use a real LLM, copy `backend/.env.example` to `backend/.env` and set `LLM_PROVIDER=groq` with a free
`GROQ_API_KEY`, or `LLM_PROVIDER=ollama` with `OLLAMA_BASE_URL=http://host.docker.internal:11434/v1`.

### Option 2: Local development (Windows PowerShell)

```powershell
# Database only
docker compose up -d db

# Backend
cd backend
py -3.12 -m venv venv      # 3.13 also works
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
python -m scripts.generate_sample_data
python -m scripts.ingest_rules
uvicorn app.main:app --reload

# Frontend (second terminal)
cd frontend
npm ci
npm run dev        # http://localhost:5173, proxies /api to :8000
```

### Option 3: Deploy online for free (Render + Neon)

The whole app (UI + API) runs as **one free Render web service** built from
[`deploy/Dockerfile`](deploy/Dockerfile), with a **free Neon Postgres** (pgvector included) as the
database. Viewers only need a browser.

1. **Database:** sign up at https://neon.tech (no card), create a project, and copy the connection
   string (`postgresql://...neon.tech/neondb?sslmode=require`).
2. **Code:** push this repo to GitHub.
3. **App:** sign up at https://render.com, choose **New → Blueprint**, pick the repo
   ([`render.yaml`](render.yaml) is detected), then paste:
   - `DATABASE_URL`: the Neon connection string (pasted as-is)
   - `GROQ_API_KEY`: your free Groq key
4. Click **Deploy**. The first build takes about 5–10 minutes. Then open `https://<service-name>.onrender.com`.

Every push to `main` redeploys automatically. Things to know about the free tier:

- The service sleeps after 15 minutes without visitors, so the first visit afterwards takes about a minute.
- Uploaded PDFs are temporary, but results stay in Neon.
- To fit the 512 MB free instance, the cloud image skips torch and uses hash embeddings
  (`EMBEDDING_PROVIDER=hash`) for the rules search. Extraction, matching, explanations and emails are
  unchanged.
- Tested under a 512 MB memory limit, peak memory was about 200 MB.

### Tests and evaluation

```powershell
cd backend
pytest                                   # needs_db tests are skipped if Postgres is down
python -m scripts.evaluate --mode ground_truth
python -m scripts.evaluate --mode mock
python -m scripts.evaluate --mode llm    # uses LLM_PROVIDER from backend/.env
python -m scripts.smoke_test             # against a running stack
```

## Evaluation

There are 12 synthetic scenarios, one for each status plus edge cases: a `/` vs `-` invoice number,
a GSTIN typo, and a tax-head swap.

| Mode | What it tests | Accuracy |
|---|---|---|
| `ground_truth` | matching + validation on the exact printed data | 12/12 |
| `mock` | regex extraction + matching + validation, offline | 12/12 |
| `llm` | real LLM extraction (Groq `openai/gpt-oss-120b`) | 12/12 |
| `llm` | real LLM extraction (Ollama `qwen2.5:7b`) | _fill in_ |

Expected totals for the sample month: ITC in books **₹16,290.00**, at risk **₹5,040.00**, safe to claim
**₹11,250.00**, unclaimed **₹720.00**.

## Buyer state

The buyer GSTIN defaults to the `gstin` in the GSTR-2B file. The state code is the first two characters of that GSTIN when it looks like a GSTIN. The upload form can override `buyer_gstin` and `buyer_state_code`. Matching uses the state saved on the run, and falls back to `BUYER_STATE_CODE` in settings (default `20`, Jharkhand) when the file has none. `BUYER_NAME` is only the signature on supplier emails.

## Accounts

Register and log in with an email and password. There is no email verification and no OAuth. The password is hashed with PBKDF2. The server stores a random session token in `auth_sessions` and sets it as the httpOnly cookie `gst_session`. The same token may be sent as `Authorization: Bearer`. It is not a JWT.

Every run and email route requires that session. Another user's run or email is a 404. A missing session is a 401. `/api/health` and the built frontend files stay public.

## API

Run statuses: `PENDING`, `PROCESSING`, `AWAITING_REVIEW`, `AWAITING_APPROVAL`, `COMPLETED`, `FAILED`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Status, DB connectivity and LLM provider (public) |
| POST | `/api/auth/register` | Create an account and set `gst_session` |
| POST | `/api/auth/login` | Log in and set `gst_session` |
| POST | `/api/auth/logout` | End the session (204) |
| GET | `/api/me` | The logged-in user |
| POST | `/api/runs` | Upload `invoices` (PDFs) + `gstr2b` (JSON), optional `buyer_gstin` and `buyer_state_code` |
| POST | `/api/runs/sample` | Start a run with the bundled sample data |
| GET | `/api/runs` | List the current user's runs |
| GET | `/api/runs/{id}` | Run status, buyer GSTIN and state, and counts |
| GET | `/api/runs/{id}/invoices` | Extracted invoices, including `EXTRACTION_FAILED` |
| PATCH | `/api/runs/{id}/invoices/{invoice_id}` | Correct fields while the run is `AWAITING_REVIEW` |
| POST | `/api/runs/{id}/continue` | Leave review: validate, match, explain, draft emails |
| GET | `/api/runs/{id}/results` | One row per invoice with status, issues, explanation, ITC at risk |
| GET | `/api/runs/{id}/report` | ITC totals, by status and by supplier |
| GET | `/api/runs/{id}/report.csv` | CSV download of the results |
| GET | `/api/runs/{id}/emails` | Supplier email drafts |
| PUT | `/api/emails/{id}` | Edit subject/body (only while `DRAFT`) |
| POST | `/api/emails/{id}/approve` | Approve a draft |
| POST | `/api/runs/{id}/resume` | Resume the agent once every draft is approved |

Money is returned as strings with two decimals. `thread_id` is the run id. `continue` resumes the review interrupt; `resume` resumes the email-approval interrupt. If the checkpoint is gone, those steps read the database and run the remaining work directly.

## Screenshots

| Upload | Results | Emails | Report |
|---|---|---|---|
| _screenshot_ | _screenshot_ | _screenshot_ | _screenshot_ |

## Limitations

- Sample data is synthetic: 6 suppliers, 12 invoices, one month.
- Only text-based PDFs; scanned invoices (OCR) are not supported.
- The GSTR-2B format is simplified (B2B invoices only; no credit/debit notes, amendments or ISD).
- Tax type compares the supplier GSTIN state with the buyer state saved on the run (see Buyer state above).
- The GST rule notes are short learning summaries, not legal advice.
- Emails are drafted and approved but never sent.

## Future work

- OCR for scanned invoices and multi-line item tables.
- Credit/debit notes, amendments (B2BA) and multi-month carry-forward.
- Supplier portal or email integration after approval.
- Multi-company support and an audit trail of edits.
- A larger labelled evaluation set with real-world invoice layouts.

> GST rule summaries in `data/gst_rules/` are for learning only. Verify on cbic-gst.gov.in.
