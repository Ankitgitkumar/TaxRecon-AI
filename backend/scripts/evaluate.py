"""Score the reconciliation against data/sample/answer_key.json.

Run from backend/:
    python -m scripts.evaluate --mode ground_truth   # books = exact printed data (tests matching only)
    python -m scripts.evaluate --mode mock           # offline regex extraction + matching
    python -m scripts.evaluate --mode llm            # real LLM from backend/.env (groq / ollama)
"""

import argparse
import json
import sys
from pathlib import Path

from app.config import settings
from app.schemas import ExtractedInvoice
from app.services.extraction import extract_invoice
from app.services.gstr2b_parser import parse_gstr2b
from app.services.llm import LLMProvider, MockProvider, get_llm
from app.services.matching import EXTRACTION_FAILED, ReconResult, normalise_invoice_no, reconcile
from app.services.report import summarize


def load_books(mode: str, sample: Path) -> tuple[dict[str, ExtractedInvoice], list[str]]:
    """Returns (books keyed by source file, source files that failed extraction)."""
    if mode == "ground_truth":
        truth = json.loads((sample / "ground_truth_books.json").read_text(encoding="utf-8"))
        return {t.pop("source_file"): ExtractedInvoice.model_validate(t) for t in truth}, []

    llm: LLMProvider = MockProvider() if mode == "mock" else get_llm()
    if mode == "llm" and llm.name == "mock":
        print("WARNING: LLM_PROVIDER is mock; set groq or ollama in backend/.env for a real LLM run.")
    books, failed = {}, []
    for pdf in sorted((sample / "invoices").glob("*.pdf")):
        outcome = extract_invoice(pdf, llm)
        if outcome.ok:
            books[pdf.name] = outcome.invoice
        else:
            print(f"  extraction failed: {pdf.name}: {outcome.error}")
            failed.append(pdf.name)
    return books, failed


def find_result(results: list[ReconResult], invoice_no: str, gstin: str) -> ReconResult | None:
    target = normalise_invoice_no(invoice_no)
    for r in results:
        effective_gstin = r.suggested_gstin or r.supplier_gstin
        if normalise_invoice_no(r.invoice_no or "") == target and effective_gstin in (gstin, None):
            return r
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mode", choices=["ground_truth", "mock", "llm"], default="ground_truth")
    args = parser.parse_args()

    sample = settings.sample_dir
    answer_key = json.loads((sample / "answer_key.json").read_text(encoding="utf-8"))
    gstr2b = parse_gstr2b((sample / "gstr2b.json").read_bytes())

    books, failed = load_books(args.mode, sample)
    results = reconcile(books, dict(enumerate(gstr2b.entries)), settings.BUYER_STATE_CODE)
    results += [ReconResult(status=EXTRACTION_FAILED, invoice_no=Path(f).stem) for f in failed]

    print(f"\nMode: {args.mode}\n")
    print(f"{'Invoice':<14} {'Expected':<24} {'Got':<24} OK")
    print("-" * 66)
    correct = 0
    for item in answer_key:
        result = find_result(results, item["invoice_no"], item["supplier_gstin"])
        got = result.status if result else "NOT FOUND"
        ok = got == item["expected_status"]
        correct += ok
        print(f"{item['invoice_no']:<14} {item['expected_status']:<24} {got:<24} {'yes' if ok else 'NO'}")

    total = len(answer_key)
    summary = summarize(results)
    print("-" * 66)
    print(f"Accuracy: {correct}/{total} ({correct / total:.0%})")
    print(f"ITC in books Rs {summary.itc_in_books:,.2f} | at risk Rs {summary.itc_at_risk:,.2f} | "
          f"safe Rs {summary.safe_to_claim:,.2f} | unclaimed Rs {summary.unclaimed_itc:,.2f}")
    return 0 if correct == total else 1


if __name__ == "__main__":
    sys.exit(main())
