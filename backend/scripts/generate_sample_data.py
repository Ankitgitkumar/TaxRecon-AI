"""Generate deterministic sample data: invoice PDFs, GSTR-2B JSON, answer key and ground truth.

Run from backend/:  python -m scripts.generate_sample_data
"""

import json
import shutil
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.utils.gstin import make_gstin

DATA_DIR = Path(__file__).resolve().parents[2] / "data"
SAMPLE_DIR = DATA_DIR / "sample"
INVOICE_DIR = SAMPLE_DIR / "invoices"

TWO_PLACES = Decimal("0.01")

BUYER = {
    "name": "Diamond Electronics Pvt Ltd",
    "state": "Jharkhand",
    "state_code": "20",
    "gstin": make_gstin("20", "AAFCD1234K"),
}

SUPPLIERS = {
    "S1": ("Sharma Traders", "Jharkhand", "20", "ABCFS1234D"),
    "S2": ("Kumar Components", "Jharkhand", "20", "AACCK5678E"),
    "S3": ("Patel Plastics", "Gujarat", "24", "AADFP9012F"),
    "S4": ("Reddy Wires Ltd", "Telangana", "36", "AAECR3456G"),
    "S5": ("Bose Packaging", "West Bengal", "19", "AAGFB7890H"),
    "S6": ("Singh Hardware", "Bihar", "10", "AAHFS2468J"),
}


@dataclass
class Scenario:
    invoice_no: str
    supplier: str
    date: str
    item: str
    qty: int
    price: int
    rate: int
    expected_status: str
    note: str
    books: dict = field(default_factory=dict)  # overrides for the PDF (books) side
    gstr2b: dict | None = field(default_factory=dict)  # overrides for the 2B row; None = no row
    has_pdf: bool = True


SCENARIOS = [
    Scenario("INV-101", "S1", "03-11-2026", "Copper PCB sheets", 50, 200, 18, "MATCHED",
             "Clean intra-state invoice."),
    Scenario("KC/2026/045", "S2", "05-11-2026", "Resistor packs", 200, 15, 18, "MATCHED",
             "Clean intra-state invoice with slashes in the number."),
    Scenario("PP-7781", "S3", "08-11-2026", "ABS plastic casing", 100, 120, 18, "MATCHED",
             "Clean inter-state invoice."),
    Scenario("RW-0932", "S4", "10-11-2026", "Insulated copper wire", 30, 450, 18, "MATCHED",
             "Clean inter-state invoice."),
    Scenario("INV-102", "S1", "12-11-2026", "Solder paste", 40, 250, 18, "MATCHED",
             "2B shows the number as INV/102; normalisation matches it.",
             gstr2b={"inum": "INV/102"}),
    Scenario("BP-3301", "S5", "14-11-2026", "Corrugated boxes", 500, 22, 12, "MISSING_IN_2B",
             "Supplier has not reported this invoice in GSTR-1.", gstr2b=None),
    Scenario("SH-5520", "S6", "15-11-2026", "Steel screws", 1000, 9, 18, "AMOUNT_MISMATCH",
             "Supplier reported taxable value 8000 instead of 9000.",
             gstr2b={"txval": Decimal("8000"), "igst": Decimal("1440"), "val": Decimal("9440")}),
    Scenario("KC/2026/051", "S2", "18-11-2026", "Capacitor reels", 100, 60, 18, "INVALID_GSTIN",
             "Invoice prints a GSTIN with a typo (7th character changed to X).",
             books={"gstin_typo": True}),
    Scenario("PP-7790", "S3", "20-11-2026", "Polycarbonate sheets", 60, 200, 18,
             "TAX_CALCULATION_ERROR", "Invoice prints IGST 2100 instead of 2160.",
             books={"igst": Decimal("2100"), "total": Decimal("14100")}),
    Scenario("RW-0951", "S4", "22-11-2026", "Cable ties", 400, 5, 18, "WRONG_TAX_TYPE",
             "Inter-state supply billed with CGST + SGST instead of IGST.",
             books={"cgst": Decimal("180"), "sgst": Decimal("180"), "igst": Decimal("0")}),
    Scenario("INV-108", "S1", "25-11-2026", "Heat sinks", 80, 75, 18, "DATE_MISMATCH",
             "2B shows the invoice date as 28-11-2026.", gstr2b={"dt": "28-11-2026"}),
    Scenario("BP-3315", "S5", "27-11-2026", "Bubble wrap rolls", 200, 30, 12, "MISSING_IN_BOOKS",
             "Invoice is in GSTR-2B but not in our books.", has_pdf=False),
]


def money(value: Decimal) -> Decimal:
    return Decimal(value).quantize(TWO_PLACES)


def fmt(value: Decimal) -> str:
    return f"{money(value):.2f}"


def supplier_info(sid: str) -> dict:
    name, state, code, pan = SUPPLIERS[sid]
    return {"name": name, "state": state, "state_code": code, "gstin": make_gstin(code, pan)}


def correct_amounts(s: Scenario) -> dict:
    """Correct taxable value and tax split for a scenario."""
    sup = supplier_info(s.supplier)
    taxable = Decimal(s.qty) * Decimal(s.price)
    tax = taxable * Decimal(s.rate) / Decimal(100)
    if sup["state_code"] == BUYER["state_code"]:
        cgst = sgst = tax / 2
        igst = Decimal(0)
    else:
        cgst = sgst = Decimal(0)
        igst = tax
    return {
        "taxable": money(taxable), "cgst": money(cgst), "sgst": money(sgst),
        "igst": money(igst), "total": money(taxable + tax),
    }


def books_record(s: Scenario) -> dict:
    """The exact data printed on the PDF."""
    sup = supplier_info(s.supplier)
    amounts = correct_amounts(s)
    for key in ("cgst", "sgst", "igst", "total"):
        if key in s.books:
            amounts[key] = money(s.books[key])
    gstin = sup["gstin"]
    if s.books.get("gstin_typo"):
        gstin = gstin[:6] + "X" + gstin[7:]
    return {
        "supplier_name": sup["name"],
        "supplier_state": sup["state"],
        "supplier_gstin": gstin,
        "invoice_no": s.invoice_no,
        "invoice_date": s.date,
        "item": s.item,
        "qty": s.qty,
        "unit_price": money(Decimal(s.price)),
        "rate": Decimal(s.rate),
        **amounts,
    }


def gstr2b_row(s: Scenario) -> dict:
    amounts = correct_amounts(s)
    row = {
        "inum": s.invoice_no,
        "dt": s.date,
        "val": amounts["total"],
        "txval": amounts["taxable"],
        "igst": amounts["igst"],
        "cgst": amounts["cgst"],
        "sgst": amounts["sgst"],
        "rt": s.rate,
    }
    row.update(s.gstr2b or {})
    for key in ("val", "txval", "igst", "cgst", "sgst"):
        row[key] = float(money(row[key]))
    return row


def draw_invoice_pdf(path: Path, rec: dict) -> None:
    """One-page, text-based invoice with fixed labels (see build guide, Phase 1)."""
    c = canvas.Canvas(str(path), pagesize=A4, invariant=1)
    x, y = 50, 800
    line_gap = 18

    def line(text: str, font: str = "Helvetica", size: int = 11) -> None:
        nonlocal y
        c.setFont(font, size)
        c.drawString(x, y, text)
        y -= line_gap

    line("TAX INVOICE", "Helvetica-Bold", 16)
    line(rec["supplier_name"], "Helvetica-Bold", 12)
    line(f"State: {rec['supplier_state']}")
    line(f"GSTIN: {rec['supplier_gstin']}")
    line(f"Invoice No: {rec['invoice_no']}")
    line(f"Invoice Date: {rec['invoice_date']}")
    y -= 8
    line("Bill To:", "Helvetica-Bold", 11)
    line(BUYER["name"])
    line(f"State: {BUYER['state']}")
    line(f"GSTIN: {BUYER['gstin']}")
    y -= 8

    columns = [50, 260, 330, 420]
    c.setFont("Helvetica-Bold", 11)
    for col, head in zip(columns, ["Description", "Qty", "Unit Price", "Amount"]):
        c.drawString(col, y, head)
    y -= line_gap
    c.setFont("Helvetica", 11)
    row = [rec["item"], str(rec["qty"]), fmt(rec["unit_price"]), fmt(rec["taxable"])]
    for col, value in zip(columns, row):
        c.drawString(col, y, value)
    y -= line_gap + 8

    line(f"Taxable Value: Rs {fmt(rec['taxable'])}")
    rate = rec["rate"]
    if rec["igst"] > 0:
        line(f"IGST @ {rate:g}%: Rs {fmt(rec['igst'])}")
    else:
        half = rate / 2
        line(f"CGST @ {half:g}%: Rs {fmt(rec['cgst'])}")
        line(f"SGST @ {half:g}%: Rs {fmt(rec['sgst'])}")
    line(f"Invoice Total: Rs {fmt(rec['total'])}", "Helvetica-Bold", 12)
    c.showPage()
    c.save()


def ground_truth_entry(rec: dict) -> dict:
    """Matches the ExtractedInvoice schema (ISO date, money as 2-decimal strings)."""
    dd, mm, yyyy = rec["invoice_date"].split("-")
    return {
        "supplier_name": rec["supplier_name"],
        "supplier_gstin": rec["supplier_gstin"],
        "invoice_no": rec["invoice_no"],
        "invoice_date": f"{yyyy}-{mm}-{dd}",
        "taxable_value": fmt(rec["taxable"]),
        "cgst": fmt(rec["cgst"]),
        "sgst": fmt(rec["sgst"]),
        "igst": fmt(rec["igst"]),
        "rate": fmt(rec["rate"]),
        "total": fmt(rec["total"]),
    }


def build_gstr2b() -> dict:
    by_supplier: dict[str, dict] = {}
    for s in SCENARIOS:
        if s.gstr2b is None:
            continue
        sup = supplier_info(s.supplier)
        block = by_supplier.setdefault(
            sup["gstin"], {"ctin": sup["gstin"], "trdnm": sup["name"], "inv": []}
        )
        block["inv"].append(gstr2b_row(s))
    return {
        "data": {
            "gstin": BUYER["gstin"],
            "rtnprd": "112026",
            "docdata": {"b2b": list(by_supplier.values())},
        }
    }


def write_json(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8", newline="\n")


def main() -> None:
    if INVOICE_DIR.exists():
        shutil.rmtree(INVOICE_DIR)
    INVOICE_DIR.mkdir(parents=True)

    ground_truth, answer_key = [], []
    for s in SCENARIOS:
        if s.has_pdf:
            rec = books_record(s)
            pdf_path = INVOICE_DIR / f"{s.invoice_no.replace('/', '_')}.pdf"
            draw_invoice_pdf(pdf_path, rec)
            ground_truth.append({"source_file": pdf_path.name, **ground_truth_entry(rec)})
        answer_key.append({
            "invoice_no": s.invoice_no,
            "supplier_gstin": supplier_info(s.supplier)["gstin"],
            "expected_status": s.expected_status,
            "note": s.note,
        })

    gstr2b = build_gstr2b()
    write_json(SAMPLE_DIR / "gstr2b.json", gstr2b)
    write_json(SAMPLE_DIR / "answer_key.json", answer_key)
    write_json(SAMPLE_DIR / "ground_truth_books.json", ground_truth)

    rows = sum(len(b["inv"]) for b in gstr2b["data"]["docdata"]["b2b"])
    print(f"Buyer GSTIN: {BUYER['gstin']}")
    print(f"PDFs: {len(ground_truth)}  GSTR-2B rows: {rows}  answer key items: {len(answer_key)}")
    print(f"Written to: {SAMPLE_DIR}")


if __name__ == "__main__":
    main()
