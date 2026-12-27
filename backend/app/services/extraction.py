"""Invoice PDF → text (pdfplumber) → LLM → validated ExtractedInvoice."""

import logging
from dataclasses import dataclass
from pathlib import Path

import pdfplumber

from app.schemas import ExtractedInvoice
from app.services.llm import LLMError, LLMProvider, get_llm

logger = logging.getLogger(__name__)

EXTRACTION_SYSTEM_PROMPT = """You extract data from Indian GST purchase invoices.
Read the invoice text and return the SUPPLIER's details (the seller, not the 'Bill To' buyer).
Rules:
- supplier_gstin: copy the supplier's 15-character GSTIN exactly as printed, even if it looks wrong.
- invoice_no: exactly as printed, keep slashes and dashes.
- invoice_date: format YYYY-MM-DD.
- Money values: plain numbers without currency symbols or commas.
- If a tax head (CGST, SGST or IGST) is not printed, use 0.
- rate: the total GST rate in percent (IGST rate, or CGST rate + SGST rate).
- Do not calculate or correct anything. Copy the printed numbers."""


@dataclass
class ExtractionOutcome:
    source_file: str
    invoice: ExtractedInvoice | None
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.invoice is not None


def pdf_to_text(path: Path) -> str:
    with pdfplumber.open(path) as pdf:
        pages = [page.extract_text() or "" for page in pdf.pages]
    text = "\n".join(pages).strip()
    if not text:
        raise ValueError("no text layer found (scanned PDFs are not supported)")
    return text


def extract_invoice_text(text: str, llm: LLMProvider | None = None) -> ExtractedInvoice:
    llm = llm or get_llm()
    user = f"<invoice_text>\n{text}\n</invoice_text>"
    return llm.complete_json(EXTRACTION_SYSTEM_PROMPT, user, ExtractedInvoice)


def extract_invoice(path: Path, llm: LLMProvider | None = None) -> ExtractionOutcome:
    """Never raises: failures come back as an outcome with `error` set."""
    try:
        text = pdf_to_text(path)
        invoice = extract_invoice_text(text, llm)
    except (LLMError, ValueError) as exc:
        logger.warning("Extraction failed for %s: %s", path.name, exc)
        return ExtractionOutcome(path.name, None, str(exc))
    except Exception as exc:  # noqa: BLE001  (corrupt PDFs raise many pdfminer error types)
        logger.warning("Could not read %s: %s", path.name, exc)
        return ExtractionOutcome(path.name, None, f"could not read PDF: {exc}")
    return ExtractionOutcome(path.name, invoice)
