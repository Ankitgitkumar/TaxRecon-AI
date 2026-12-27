"""Runs the LangGraph agent for a run and keeps the run status up to date.

PROCESSING → AWAITING_REVIEW (paused after extract) → continue → AWAITING_APPROVAL
(paused at human_approval) → COMPLETED, or FAILED with the error.
"""

import logging
import uuid

from langgraph.types import Command

from app.agent.graph import (
    draft_emails_node,
    explain_node,
    get_graph,
    report_node,
    thread_config,
    validate_and_match_node,
)
from app.db import SessionLocal
from app.models import Run, RunStatus

logger = logging.getLogger(__name__)

_PAUSE_STATUS = {
    "review_invoices": RunStatus.AWAITING_REVIEW,
    "approve_emails": RunStatus.AWAITING_APPROVAL,
}


def set_status(run_id: uuid.UUID, status: str, error: str | None = None) -> None:
    with SessionLocal() as db:
        run = db.get(Run, run_id)
        run.status = status
        run.error = error
        db.commit()


def _pause_action(run_id: uuid.UUID) -> str | None:
    """Which interrupt the graph is sitting on, or None if it has finished."""
    snapshot = get_graph().get_state(thread_config(run_id))
    if not snapshot.next:
        return None
    for task in getattr(snapshot, "tasks", ()) or ():
        for intr in getattr(task, "interrupts", ()) or ():
            value = getattr(intr, "value", None)
            if isinstance(value, dict) and value.get("action"):
                return str(value["action"])
    nxt = snapshot.next[0]
    if nxt == "review":
        return "review_invoices"
    if nxt == "human_approval":
        return "approve_emails"
    return None


def _status_after_invoke(run_id: uuid.UUID) -> str:
    action = _pause_action(run_id)
    if action in _PAUSE_STATUS:
        return _PAUSE_STATUS[action]
    if action:
        return RunStatus.PROCESSING
    return RunStatus.COMPLETED


def process_run(run_id: uuid.UUID) -> None:
    """Background task: extract, then pause so a person can correct the fields. Does not match yet."""
    set_status(run_id, RunStatus.PROCESSING)
    try:
        get_graph().invoke({"run_id": str(run_id)}, thread_config(run_id))
        set_status(run_id, _status_after_invoke(run_id))
    except Exception as exc:  # noqa: BLE001
        logger.exception("Run %s failed", run_id)
        set_status(run_id, RunStatus.FAILED, f"{type(exc).__name__}: {exc}")


def continue_after_review(run_id: uuid.UUID) -> None:
    """After the field check: validate_and_match → explain → draft_emails, then pause for email approval."""
    set_status(run_id, RunStatus.PROCESSING)
    try:
        graph = get_graph()
        config = thread_config(run_id)
        state = {"run_id": str(run_id)}
        if graph.get_state(config).next:
            graph.invoke(Command(resume={"reviewed": True}), config)
            set_status(run_id, _status_after_invoke(run_id))
        else:
            # Checkpoint lost. Matching reads the (possibly edited) invoices from the database.
            logger.warning("No paused graph for run %s; running match, explain and drafts directly", run_id)
            validate_and_match_node(state)
            explain_node(state)
            draft_emails_node(state)
            set_status(run_id, RunStatus.AWAITING_APPROVAL)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Continue of run %s failed", run_id)
        set_status(run_id, RunStatus.FAILED, f"{type(exc).__name__}: {exc}")
        raise


def resume_run(run_id: uuid.UUID) -> None:
    """Continue after approval: human_approval → report → COMPLETED."""
    try:
        graph = get_graph()
        config = thread_config(run_id)
        if graph.get_state(config).next:
            graph.invoke(Command(resume={"approved": True}), config)
        else:
            # Checkpoint lost (e.g. in-memory checkpointer after a restart). All data is in the DB.
            logger.warning("No paused graph for run %s; running the report step directly", run_id)
            report_node({"run_id": str(run_id)})
        set_status(run_id, RunStatus.COMPLETED)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Resume of run %s failed", run_id)
        set_status(run_id, RunStatus.FAILED, f"{type(exc).__name__}: {exc}")
        raise
