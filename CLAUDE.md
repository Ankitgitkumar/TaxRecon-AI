# CLAUDE.md

Guidance for AI coding assistants working in this repo.

## Project
GST reconciliation agent: purchase invoice PDFs + GSTR-2B JSON → extraction (LLM) → validation and
matching (plain Python) → explanations (LLM + RAG) → supplier email drafts (LLM) → human approval → report.

## Core rule
The LLM is used only for extraction, explanations and email drafts. All money, matching, validation,
statuses and totals are plain Python with `Decimal`. Every LLM JSON output is parsed into a Pydantic
model, retried once with the validation error, then marked `EXTRACTION_FAILED`.

## Conventions
- Windows + PowerShell for local commands. Use `pathlib` for every path.
- All Python commands run from `backend/` (e.g. `python -m scripts.generate_sample_data`).
- All imports start with `app.`.
- Python deps pinned with `==` in `backend/requirements.txt`; npm deps exact, `package-lock.json` committed.
- `logging` in the app, `print` only in scripts.
- `LLM_PROVIDER=mock` runs everything offline (regex extraction, template text, hash embeddings).
- Tests: `pytest` from `backend/`. Tests marked `needs_db` are skipped when Postgres is unreachable.
- Emails are never sent.
