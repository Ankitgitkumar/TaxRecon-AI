"""LangGraph agent for one reconciliation run.

extract → review (interrupt) → validate_and_match → explain → draft_emails → human_approval (interrupt) → report

The graph state is only the run_id. Every node reads its inputs from and writes its outputs to the
database, so nothing is lost between steps or across either pause. thread_id = run_id.

The two interrupts are resumed by different endpoints, which check the run status first:
POST /api/runs/{id}/continue only from AWAITING_REVIEW, POST /api/runs/{id}/resume only from
AWAITING_APPROVAL. Each Command(resume) runs until the next interrupt.
"""

import logging
import uuid
from typing import Any, TypedDict

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt
from sqlalchemy import delete, select

from app.config import settings
from app.db import SessionLocal, get_engine, is_postgres
from app.models import EmailDraft, ExtractionStatus, Gstr2bEntryRow, Invoice, MatchResult, Run
from app.schemas import ExtractedInvoice, Gstr2bEntry
from app.services.email_drafter import draft_email, group_by_supplier
from app.services.explainer import explain, retrieval_query
from app.services.extraction import extract_invoice
from app.services.gstr2b_parser import parse_gstr2b
from app.services.matching import EXTRACTION_FAILED, MATCHED, reconcile
from app.services.report import summarize
from app.services.rules_rag import search_rules

logger = logging.getLogger(__name__)

EXTRACTED_FIELDS = list(ExtractedInvoice.model_fields)
GSTR2B_FIELDS = list(Gstr2bEntry.model_fields)


class RunState(TypedDict):
    run_id: str


def _run_uuid(state: RunState) -> uuid.UUID:
    return uuid.UUID(state["run_id"])


# ---------- nodes ----------

def extract_node(state: RunState) -> RunState:
    run_id = _run_uuid(state)
    with SessionLocal() as db:
        db.execute(delete(MatchResult).where(MatchResult.run_id == run_id))
        db.execute(delete(Invoice).where(Invoice.run_id == run_id))
        db.execute(delete(Gstr2bEntryRow).where(Gstr2bEntryRow.run_id == run_id))

        for pdf in sorted(settings.run_invoices_dir(run_id).glob("*.pdf")):
            outcome = extract_invoice(pdf)
            row = Invoice(run_id=run_id, source_file=outcome.source_file)
            if outcome.ok:
                row.extraction_status = ExtractionStatus.EXTRACTED
                for field, value in outcome.invoice.model_dump().items():
                    setattr(row, field, value)
            else:
                row.extraction_status = ExtractionStatus.EXTRACTION_FAILED
                row.extraction_error = outcome.error
            db.add(row)

        parsed = parse_gstr2b(settings.run_gstr2b_path(run_id).read_bytes())
        for entry in parsed.entries:
            db.add(Gstr2bEntryRow(run_id=run_id, **entry.model_dump()))
        run = db.get(Run, run_id)
        run.period = parsed.period or run.period
        db.commit()
    return state


def review_node(state: RunState) -> RunState:
    # Pauses after extraction. Resumed by POST /api/runs/{id}/continue once the user has checked fields.
    interrupt({"run_id": state["run_id"], "action": "review_invoices"})
    return state


def validate_and_match_node(state: RunState) -> RunState:
    run_id = _run_uuid(state)
    with SessionLocal() as db:
        run = db.get(Run, run_id)
        buyer_state = (run.buyer_state_code if run and run.buyer_state_code else None) or settings.BUYER_STATE_CODE
        invoices = list(db.scalars(select(Invoice).where(Invoice.run_id == run_id).order_by(Invoice.id)))
        entries = list(db.scalars(
            select(Gstr2bEntryRow).where(Gstr2bEntryRow.run_id == run_id).order_by(Gstr2bEntryRow.id)
        ))
        books = {
            inv.id: ExtractedInvoice.model_validate({f: getattr(inv, f) for f in EXTRACTED_FIELDS})
            for inv in invoices if inv.extraction_status == ExtractionStatus.EXTRACTED
        }
        gstr2b = {e.id: Gstr2bEntry.model_validate({f: getattr(e, f) for f in GSTR2B_FIELDS}) for e in entries}

        db.execute(delete(MatchResult).where(MatchResult.run_id == run_id))
        for r in reconcile(books, gstr2b, buyer_state):
            db.add(MatchResult(
                run_id=run_id, invoice_id=r.book_key, gstr2b_entry_id=r.gstr2b_key, status=r.status,
                issues=[i.model_dump() for i in r.issues], supplier_gstin=r.supplier_gstin,
                supplier_name=r.supplier_name, invoice_no=r.invoice_no, invoice_date=r.invoice_date,
                taxable_value=r.taxable_value, books_tax=r.books_tax, gstr2b_tax=r.gstr2b_tax,
                itc_at_risk=r.itc_at_risk, unclaimed_itc=r.unclaimed_itc, suggested_gstin=r.suggested_gstin,
            ))
        for inv in invoices:
            if inv.extraction_status == ExtractionStatus.EXTRACTION_FAILED:
                db.add(MatchResult(
                    run_id=run_id, invoice_id=inv.id, status=EXTRACTION_FAILED, invoice_no=inv.source_file,
                    issues=[{"code": EXTRACTION_FAILED, "message": inv.extraction_error or "unknown error"}],
                ))
        db.commit()
    return state


def explain_node(state: RunState) -> RunState:
    run_id = _run_uuid(state)
    with SessionLocal() as db:
        results = list(db.scalars(select(MatchResult).where(
            MatchResult.run_id == run_id, MatchResult.status != MATCHED, MatchResult.explanation.is_(None)
        ).order_by(MatchResult.id)))
        for result in results:
            try:
                rules = search_rules(db, retrieval_query(result))
            except Exception as exc:  # noqa: BLE001  (an empty or missing knowledge base must not stop the run)
                logger.warning("Rule retrieval failed, explaining without rules: %s", exc)
                db.rollback()
                rules = []
            result.explanation = explain(result, rules)
            db.commit()
    return state


def draft_emails_node(state: RunState) -> RunState:
    run_id = _run_uuid(state)
    with SessionLocal() as db:
        run = db.get(Run, run_id)
        results = list(db.scalars(select(MatchResult).where(MatchResult.run_id == run_id).order_by(MatchResult.id)))
        db.execute(delete(EmailDraft).where(EmailDraft.run_id == run_id))
        for gstin, supplier_results in group_by_supplier(results).items():
            subject, body = draft_email(gstin, supplier_results, run.period)
            db.add(EmailDraft(
                run_id=run_id, supplier_gstin=gstin, supplier_name=supplier_results[0].supplier_name,
                subject=subject, body=body,
            ))
        db.commit()
    return state


def human_approval_node(state: RunState) -> RunState:
    # Pauses the graph. Resumed by POST /api/runs/{id}/resume once every draft is APPROVED.
    interrupt({"run_id": state["run_id"], "action": "approve_emails"})
    return state


def report_node(state: RunState) -> RunState:
    run_id = _run_uuid(state)
    with SessionLocal() as db:
        results = list(db.scalars(select(MatchResult).where(MatchResult.run_id == run_id)))
    summary = summarize(results)
    logger.info(
        "Run %s report: ITC in books %s, at risk %s, safe %s, unclaimed %s",
        run_id, summary.itc_in_books, summary.itc_at_risk, summary.safe_to_claim, summary.unclaimed_itc,
    )
    return state


# ---------- graph ----------

def build_graph(checkpointer: BaseCheckpointSaver) -> Any:
    builder = StateGraph(RunState)
    builder.add_node("extract", extract_node)
    builder.add_node("review", review_node)
    builder.add_node("validate_and_match", validate_and_match_node)
    builder.add_node("explain", explain_node)
    builder.add_node("draft_emails", draft_emails_node)
    builder.add_node("human_approval", human_approval_node)
    builder.add_node("report", report_node)
    builder.add_edge(START, "extract")
    builder.add_edge("extract", "review")
    builder.add_edge("review", "validate_and_match")
    builder.add_edge("validate_and_match", "explain")
    builder.add_edge("explain", "draft_emails")
    builder.add_edge("draft_emails", "human_approval")
    builder.add_edge("human_approval", "report")
    builder.add_edge("report", END)
    return builder.compile(checkpointer=checkpointer)


_graph: Any = None
_pg_connection: Any = None


def _make_checkpointer() -> BaseCheckpointSaver:
    global _pg_connection
    if settings.CHECKPOINTER.lower() != "postgres" or not is_postgres():
        return MemorySaver()
    import psycopg
    from langgraph.checkpoint.postgres import PostgresSaver
    from psycopg.rows import dict_row

    # Same database as the app engine, as a plain libpq DSN for psycopg.
    dsn = get_engine().url.set(drivername="postgresql").render_as_string(hide_password=False)
    _pg_connection = psycopg.connect(dsn, autocommit=True, prepare_threshold=0, row_factory=dict_row)
    saver = PostgresSaver(_pg_connection)
    saver.setup()
    return saver


def get_graph() -> Any:
    global _graph
    if _graph is None:
        _graph = build_graph(_make_checkpointer())
    return _graph


def reset_graph() -> None:
    """Forget the compiled graph and checkpointer (used by tests)."""
    global _graph, _pg_connection
    _graph = None
    if _pg_connection is not None:
        _pg_connection.close()
        _pg_connection = None


def thread_config(run_id: uuid.UUID | str) -> dict:
    return {"configurable": {"thread_id": str(run_id)}}
