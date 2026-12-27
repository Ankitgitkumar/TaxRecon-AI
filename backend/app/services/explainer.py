"""Plain-English explanation of a reconciliation result, grounded in retrieved GST rules.

The numbers and status come from our code. The LLM only phrases them. Output that mentions an
amount not present in the facts is rejected and replaced by a deterministic template.
"""

import logging
import re
from decimal import Decimal, InvalidOperation
from typing import Any

from app.services.llm import LLMError, LLMProvider, facts_block, get_llm
from app.services.rules_rag import RuleHit

logger = logging.getLogger(__name__)

EXPLAINER_SYSTEM_PROMPT = """You explain GST purchase reconciliation results to an accounts team in India.
Write 2 to 4 plain-English sentences that say what is wrong, why it matters for input tax credit (ITC),
and what should happen next. Cite the one most relevant rule from the provided rules by its name
(for example "Section 16(2)(aa) CGST Act").
Strict rules:
- Use ONLY the numbers, GSTINs, dates and statuses given in the facts. Never calculate or invent numbers.
- Write money as "Rs" followed by the amount exactly as given.
- Do not cite any rule that is not in the provided rules.
- No greetings, no bullet points, no markdown."""

# Extra search words per status so retrieval finds the right note.
RETRIEVAL_HINTS = {
    "MISSING_IN_2B": "invoice missing from GSTR-2B supplier GSTR-1 Section 16(2)(aa) ITC",
    "MISSING_IN_BOOKS": "invoice in GSTR-2B but missing from the books purchase register unclaimed ITC",
    "INVALID_GSTIN": "wrong GSTIN checksum structure tax invoice contents Rule 46",
    "TAX_CALCULATION_ERROR": "tax amount wrong rate taxable value credit note debit note Section 34",
    "WRONG_TAX_TYPE": "wrong tax head IGST CGST SGST inter-state intra-state Section 7 Section 8",
    "AMOUNT_MISMATCH": "amount mismatch GSTR-1 amendment credit note debit note taxable value",
    "DATE_MISMATCH": "invoice date difference GSTR-1 amendment time limit",
}


def retrieval_query(result: Any) -> str:
    messages = " ".join(i["message"] if isinstance(i, dict) else i.message for i in result.issues or [])
    return f"{RETRIEVAL_HINTS.get(result.status, result.status)} {messages}".strip()


def _money(value: Decimal | None) -> str | None:
    return None if value is None else f"{value:.2f}"


def build_facts(result: Any, rules: list[RuleHit]) -> dict:
    issues = [i if isinstance(i, dict) else i.model_dump() for i in result.issues or []]
    return {
        "task": "explanation",
        "status": result.status,
        "invoice_no": result.invoice_no,
        "supplier_name": result.supplier_name,
        "supplier_gstin": result.supplier_gstin,
        "suggested_gstin": result.suggested_gstin,
        "books_tax": _money(result.books_tax),
        "gstr2b_tax": _money(result.gstr2b_tax),
        "itc_at_risk": _money(result.itc_at_risk),
        "unclaimed_itc": _money(result.unclaimed_itc),
        "issues": issues,
        "rules": [{"name": r.section.split(" - ")[0], "text": r.content} for r in rules],
    }


def _status_sentence(f: dict) -> str:
    who = f"Invoice {f['invoice_no']} from {f['supplier_name']}"
    status = f["status"]
    if status == "MISSING_IN_2B":
        return f"{who} is in our books but does not appear in GSTR-2B, so the supplier has not reported it."
    if status == "MISSING_IN_BOOKS":
        return f"{who} appears in GSTR-2B but is not recorded in our purchase books."
    if status == "INVALID_GSTIN":
        tail = f" GSTR-2B shows {f['suggested_gstin']} for the same invoice." if f.get("suggested_gstin") else ""
        return f"{who} carries GSTIN {f['supplier_gstin']}, which fails the GSTIN checksum.{tail}"
    first_issue = f["issues"][0]["message"] if f["issues"] else ""
    return f"{who} has status {status}: {first_issue}"


def template_explanation(f: dict) -> str:
    """Deterministic explanation from facts only (mock provider and safety fallback)."""
    sentences = [_status_sentence(f)]
    if f["status"] == "MISSING_IN_BOOKS":
        sentences.append(f"Unclaimed ITC of Rs {f['unclaimed_itc']} is not claimed until we verify and record it.")
    elif f.get("itc_at_risk") and Decimal(f["itc_at_risk"]) > 0:
        sentences.append(f"ITC of Rs {f['itc_at_risk']} is at risk until the supplier fixes this.")
    else:
        sentences.append("No ITC is at risk, but the record should be corrected.")
    if f["rules"]:
        sentences.append(f"Relevant rule: {f['rules'][0]['name']}.")
    return " ".join(sentences)


_NUMBER_RE = re.compile(r"\d[\d,]*(?:\.\d+)?")
_AMOUNT_RE = re.compile(r"(?:Rs\.?|₹|INR)\s*(\d[\d,]*(?:\.\d+)?)", re.IGNORECASE)


def _to_decimal(text: str) -> Decimal | None:
    try:
        return Decimal(text.replace(",", ""))
    except InvalidOperation:
        return None


def amounts_are_grounded(text: str, facts: dict) -> bool:
    """Every 'Rs <amount>' in the output must be a number that appears in the facts."""
    source = str({k: v for k, v in facts.items() if k != "rules"})
    allowed = {d for d in map(_to_decimal, _NUMBER_RE.findall(source)) if d is not None}
    for amount in _AMOUNT_RE.findall(text):
        value = _to_decimal(amount)
        if value is None or value not in allowed:
            return False
    return True


def explain(result: Any, rules: list[RuleHit], llm: LLMProvider | None = None) -> str:
    facts = build_facts(result, rules)
    if result.status == "EXTRACTION_FAILED":
        error = facts["issues"][0]["message"] if facts["issues"] else "unknown error"
        return f"The invoice file {result.invoice_no} could not be read automatically ({error}). Enter it manually."
    llm = llm or get_llm()
    user = f"Explain this reconciliation result.\n{facts_block(facts)}"
    try:
        text = llm.complete_text(EXPLAINER_SYSTEM_PROMPT, user)
    except LLMError as exc:
        logger.warning("Explainer LLM failed, using template: %s", exc)
        return template_explanation(facts)
    if not text or not amounts_are_grounded(text, facts):
        logger.warning("Explanation for %s used ungrounded amounts; using template", result.invoice_no)
        return template_explanation(facts)
    return text
