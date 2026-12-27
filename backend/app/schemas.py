"""Pydantic models: LLM output schemas, parsed inputs and API responses."""

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, field_validator

TWO_PLACES = Decimal("0.01")
ZERO = Decimal("0.00")


def to_money(value: Any) -> Decimal:
    """Parse '₹1,234.5', 'Rs 1234.50', 1234.5 → Decimal('1234.50'). None/'' → 0."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return ZERO
    if isinstance(value, (int, Decimal)):
        return Decimal(value).quantize(TWO_PLACES)
    if isinstance(value, float):
        return Decimal(str(value)).quantize(TWO_PLACES)
    cleaned = re.sub(r"(?i)rs\.?|inr|₹|,|\s", "", str(value))
    try:
        return Decimal(cleaned).quantize(TWO_PLACES)
    except InvalidOperation as exc:
        raise ValueError(f"not a money amount: {value!r}") from exc


def parse_date(value: Any) -> date:
    """Accept date objects, ISO 'YYYY-MM-DD', or Indian 'DD-MM-YYYY' / 'DD/MM/YYYY'."""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    for pattern, order in ((r"(\d{4})-(\d{2})-(\d{2})", "ymd"), (r"(\d{2})[-/.](\d{2})[-/.](\d{4})", "dmy")):
        m = re.fullmatch(pattern, text)
        if m:
            a, b, c = (int(x) for x in m.groups())
            return date(a, b, c) if order == "ymd" else date(c, b, a)
    raise ValueError(f"unrecognised date: {value!r} (expected DD-MM-YYYY or YYYY-MM-DD)")


MoneyOut = Annotated[Decimal, PlainSerializer(lambda v: f"{v:.2f}", return_type=str)]
OptMoneyOut = Annotated[
    Decimal | None, PlainSerializer(lambda v: None if v is None else f"{v:.2f}", return_type=str | None)
]


# ---------- LLM output ----------

class ExtractedInvoice(BaseModel):
    """Fields the LLM extracts from one purchase invoice PDF."""

    supplier_name: str = Field(min_length=1)
    supplier_gstin: str = Field(min_length=1, description="15-character GSTIN exactly as printed")
    invoice_no: str = Field(min_length=1)
    invoice_date: date
    taxable_value: Decimal
    cgst: Decimal = ZERO
    sgst: Decimal = ZERO
    igst: Decimal = ZERO
    rate: Decimal = Field(description="Total GST rate in percent, e.g. 18")
    total: Decimal

    @field_validator("supplier_name", "supplier_gstin", "invoice_no", mode="before")
    @classmethod
    def _strip(cls, v: Any) -> Any:
        return v.strip() if isinstance(v, str) else v

    @field_validator("supplier_gstin")
    @classmethod
    def _upper_gstin(cls, v: str) -> str:
        return v.replace(" ", "").upper()

    @field_validator("invoice_date", mode="before")
    @classmethod
    def _date(cls, v: Any) -> date:
        return parse_date(v)

    @field_validator("taxable_value", "cgst", "sgst", "igst", "total", mode="before")
    @classmethod
    def _money(cls, v: Any) -> Decimal:
        return to_money(v)

    @field_validator("rate", mode="before")
    @classmethod
    def _rate(cls, v: Any) -> Decimal:
        if isinstance(v, str):
            v = v.replace("%", "")
        return to_money(v)

    @property
    def total_tax(self) -> Decimal:
        return self.cgst + self.sgst + self.igst


# ---------- Parsed GSTR-2B ----------

class Gstr2bEntry(BaseModel):
    supplier_gstin: str
    supplier_name: str | None = None
    invoice_no: str
    invoice_date: date
    invoice_value: Decimal
    taxable_value: Decimal
    igst: Decimal = ZERO
    cgst: Decimal = ZERO
    sgst: Decimal = ZERO
    rate: Decimal | None = None

    @property
    def total_tax(self) -> Decimal:
        return self.cgst + self.sgst + self.igst


class Gstr2bReturn(BaseModel):
    buyer_gstin: str | None
    period: str | None
    entries: list[Gstr2bEntry]


# ---------- Reconciliation ----------

class Issue(BaseModel):
    code: str
    message: str


# ---------- API responses ----------

class RunCreated(BaseModel):
    run_id: str


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    period: str | None
    status: str
    error: str | None
    buyer_gstin: str | None = None
    buyer_state_code: str | None = None
    created_at: datetime

    @field_validator("id", mode="before")
    @classmethod
    def _uuid_str(cls, v: Any) -> str:
        return str(v)


class RunDetail(RunOut):
    counts: dict[str, Any]


class ResultRow(BaseModel):
    id: int
    invoice_no: str | None
    supplier_name: str | None
    supplier_gstin: str | None
    invoice_date: date | None
    taxable_value: OptMoneyOut
    total_tax: OptMoneyOut
    status: str
    issues: list[Issue]
    explanation: str | None
    itc_at_risk: MoneyOut
    unclaimed_itc: MoneyOut
    suggested_gstin: str | None


class SupplierRisk(BaseModel):
    supplier_name: str
    supplier_gstin: str | None
    itc_at_risk: MoneyOut


class ReportOut(BaseModel):
    run_id: str
    period: str | None
    itc_in_books: MoneyOut
    itc_at_risk: MoneyOut
    safe_to_claim: MoneyOut
    unclaimed_itc: MoneyOut
    at_risk_by_status: dict[str, MoneyOut]
    at_risk_by_supplier: list[SupplierRisk]
    counts_by_status: dict[str, int]


class EmailOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    run_id: str
    supplier_gstin: str
    supplier_name: str | None
    subject: str
    body: str
    status: str
    updated_at: datetime

    @field_validator("run_id", mode="before")
    @classmethod
    def _uuid_str(cls, v: Any) -> str:
        return str(v)


class EmailUpdate(BaseModel):
    subject: str | None = Field(default=None, min_length=1, max_length=500)
    body: str | None = Field(default=None, min_length=1)


class InvoiceOut(BaseModel):
    """One books invoice after extraction, including rows the AI could not read."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    source_file: str
    extraction_status: str
    extraction_error: str | None
    supplier_name: str | None
    supplier_gstin: str | None
    invoice_no: str | None
    invoice_date: date | None
    taxable_value: OptMoneyOut
    cgst: OptMoneyOut
    sgst: OptMoneyOut
    igst: OptMoneyOut
    rate: OptMoneyOut
    total: OptMoneyOut


class InvoiceUpdate(BaseModel):
    """Fields a person can correct after extraction, before matching starts."""

    supplier_name: str | None = None
    supplier_gstin: str | None = None
    invoice_no: str | None = None
    invoice_date: date | None = None
    taxable_value: Decimal | None = None
    cgst: Decimal | None = None
    sgst: Decimal | None = None
    igst: Decimal | None = None
    rate: Decimal | None = None
    total: Decimal | None = None

    @field_validator("supplier_name", "supplier_gstin", "invoice_no", mode="before")
    @classmethod
    def _blank_text(cls, value: Any) -> Any:
        if not isinstance(value, str):
            return value
        text = value.strip()
        return text or None

    @field_validator("invoice_date", mode="before")
    @classmethod
    def _date(cls, value: Any) -> date | None:
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        return parse_date(value)

    @field_validator("taxable_value", "cgst", "sgst", "igst", "rate", "total", mode="before")
    @classmethod
    def _money(cls, value: Any) -> Decimal | None:
        if value is None or (isinstance(value, str) and not value.strip()):
            return None
        return to_money(value)
