"""One email draft per supplier with problems. Facts come from our data; the LLM only writes the prose.

Emails are never sent. They are drafts for a human to edit and approve.
"""

import logging
import re
from collections import defaultdict
from datetime import date
from typing import Any

from app.config import settings
from app.services.explainer import amounts_are_grounded
from app.services.llm import LLMError, LLMProvider, facts_block, get_llm

logger = logging.getLogger(__name__)

# Our-side problems are fixed internally, not by the supplier.
NOT_FOR_SUPPLIER = {"MATCHED", "MISSING_IN_BOOKS", "EXTRACTION_FAILED"}

EMAIL_SYSTEM_PROMPT = """You write short, polite emails from an Indian company's accounts team to a supplier,
asking them to correct GST invoice problems.
Strict rules:
- Use ONLY the facts given. Never invent or recalculate numbers, GSTINs or dates.
- Mention every invoice in the facts, with its problem and the requested fix.
- Write money as "Rs" followed by the amount exactly as given.
- Write only the email body: no "Subject:" line (the subject is set separately).
- Keep it under 200 words. Plain text, no markdown.
- End with exactly this signature on its own lines:
Thank you,
{signature}"""

FIX_BY_STATUS = {
    "MISSING_IN_2B": "Please report this invoice in your GSTR-1 against our GSTIN so it appears in our GSTR-2B.",
    "INVALID_GSTIN": "Please issue a corrected invoice showing your correct GSTIN.",
    "TAX_CALCULATION_ERROR": "Please issue a corrected invoice, or a credit/debit note, with the correct tax amount.",
    "WRONG_TAX_TYPE": "Please issue a corrected invoice with the correct tax head and report it the same way in GSTR-1.",
    "AMOUNT_MISMATCH": "Please amend this invoice in your GSTR-1 so it matches the invoice issued to us.",
    "DATE_MISMATCH": "Please amend the invoice date in your GSTR-1 to match the invoice.",
}

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
          "October", "November", "December"]


def signature() -> str:
    return f"Accounts Team, {settings.BUYER_NAME}"


def period_label(period: str | None) -> str:
    """GSTR-2B return period 'MMYYYY' → 'November 2026'."""
    if period and len(period) == 6 and period.isdigit() and 1 <= int(period[:2]) <= 12:
        return f"{MONTHS[int(period[:2]) - 1]} {period[2:]}"
    return period or "the current period"


def _issue_messages(result: Any) -> list[str]:
    return [i["message"] if isinstance(i, dict) else i.message for i in result.issues or []]


def fix_instruction(result: Any) -> str:
    fix = FIX_BY_STATUS.get(result.status, "Please review this invoice.")
    if result.status == "INVALID_GSTIN" and result.suggested_gstin:
        fix = f"Please issue a corrected invoice showing your correct GSTIN ({result.suggested_gstin})."
    return fix


def group_by_supplier(results: list[Any]) -> dict[str, list[Any]]:
    """Supplier key = corrected GSTIN when known, so typo invoices go to the right supplier."""
    groups: dict[str, list[Any]] = defaultdict(list)
    for r in results:
        if r.status in NOT_FOR_SUPPLIER:
            continue
        groups[r.suggested_gstin or r.supplier_gstin or "UNKNOWN"].append(r)
    return dict(groups)


def build_facts(supplier_gstin: str, results: list[Any], period: str | None) -> dict:
    items = []
    for r in results:
        when = r.invoice_date.strftime("%d-%m-%Y") if isinstance(r.invoice_date, date) else r.invoice_date
        items.append({
            "invoice_no": r.invoice_no,
            "invoice_date": when,
            "status": r.status,
            "problem": " ".join(_issue_messages(r)),
            "fix": fix_instruction(r),
        })
    return {
        "task": "email",
        "supplier_name": results[0].supplier_name,
        "supplier_gstin": supplier_gstin,
        "buyer_name": settings.BUYER_NAME,
        "period": period_label(period),
        "items": items,
        "signature": signature(),
    }


def subject_for(facts: dict) -> str:
    return f"GST invoice corrections needed - {facts['period']} - {facts['buyer_name']}"


def template_email_body(f: dict) -> str:
    """Deterministic email from facts only (mock provider and safety fallback)."""
    lines = [
        f"Dear {f['supplier_name']} team,",
        "",
        f"While reconciling our purchase records with GSTR-2B for {f['period']}, we found the following "
        "issues with your invoices:",
        "",
    ]
    for n, item in enumerate(f["items"], start=1):
        lines.append(f"{n}. Invoice {item['invoice_no']} dated {item['invoice_date']}: {item['problem']} {item['fix']}")
    lines += [
        "",
        "Could you please make these corrections at the earliest so that we can claim input tax credit on time? "
        "Kindly reply once done.",
        "",
        "Thank you,",
        f["signature"],
    ]
    return "\n".join(lines)


def strip_subject_line(body: str) -> str:
    """Drop a leading 'Subject: ...' line if the LLM added one anyway."""
    return re.sub(r"\A\s*subject:[^\n]*\n+", "", body, flags=re.IGNORECASE).strip()


def _body_is_valid(body: str, facts: dict) -> bool:
    has_all_invoices = all(item["invoice_no"] in body for item in facts["items"])
    return has_all_invoices and facts["signature"] in body and amounts_are_grounded(body, facts)


def draft_email(supplier_gstin: str, results: list[Any], period: str | None,
                llm: LLMProvider | None = None) -> tuple[str, str]:
    """Returns (subject, body)."""
    facts = build_facts(supplier_gstin, results, period)
    llm = llm or get_llm()
    system = EMAIL_SYSTEM_PROMPT.format(signature=facts["signature"])
    try:
        body = llm.complete_text(system, f"Write the email.\n{facts_block(facts)}")
    except LLMError as exc:
        logger.warning("Email LLM failed for %s, using template: %s", supplier_gstin, exc)
        body = ""
    body = strip_subject_line(body)
    if not _body_is_valid(body, facts):
        if body:
            logger.warning("Email draft for %s failed checks; using template", supplier_gstin)
        body = template_email_body(facts)
    return subject_for(facts), body
