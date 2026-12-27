"""Flatten a (simplified) GSTR-2B JSON into Gstr2bEntry rows. Plain code, no LLM."""

import json
from typing import Any

from pydantic import ValidationError

from app.schemas import Gstr2bEntry, Gstr2bReturn, parse_date, to_money


class Gstr2bParseError(ValueError):
    pass


def _load(source: bytes | str | dict) -> dict:
    if isinstance(source, dict):
        return source
    try:
        return json.loads(source)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise Gstr2bParseError(f"GSTR-2B file is not valid JSON: {exc}") from exc


def _entry(supplier: dict, inv: dict, where: str) -> Gstr2bEntry:
    try:
        return Gstr2bEntry(
            supplier_gstin=str(supplier["ctin"]).strip().upper(),
            supplier_name=supplier.get("trdnm"),
            invoice_no=str(inv["inum"]).strip(),
            invoice_date=parse_date(inv["dt"]),
            invoice_value=to_money(inv.get("val")),
            taxable_value=to_money(inv["txval"]),
            igst=to_money(inv.get("igst")),
            cgst=to_money(inv.get("cgst")),
            sgst=to_money(inv.get("sgst")),
            rate=to_money(inv["rt"]) if inv.get("rt") is not None else None,
        )
    except KeyError as exc:
        raise Gstr2bParseError(f"{where}: missing field {exc}") from exc
    except (ValueError, ValidationError) as exc:
        raise Gstr2bParseError(f"{where}: {exc}") from exc


def parse_gstr2b(source: bytes | str | dict) -> Gstr2bReturn:
    payload = _load(source)
    data: Any = payload.get("data", payload) if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        raise Gstr2bParseError("GSTR-2B JSON must be an object with a 'data' key")
    b2b = data.get("docdata", {}).get("b2b")
    if not isinstance(b2b, list):
        raise Gstr2bParseError("GSTR-2B JSON has no data.docdata.b2b list")

    entries: list[Gstr2bEntry] = []
    for i, supplier in enumerate(b2b):
        if "ctin" not in supplier:
            raise Gstr2bParseError(f"b2b[{i}]: missing field 'ctin'")
        for j, inv in enumerate(supplier.get("inv", [])):
            entries.append(_entry(supplier, inv, f"b2b[{i}].inv[{j}]"))
    return Gstr2bReturn(buyer_gstin=data.get("gstin"), period=data.get("rtnprd"), entries=entries)
