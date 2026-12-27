from decimal import Decimal

import pytest

from app.services.gstr2b_parser import Gstr2bParseError, parse_gstr2b
from tests.conftest import SAMPLE_DIR


def test_parse_sample() -> None:
    parsed = parse_gstr2b((SAMPLE_DIR / "gstr2b.json").read_bytes())
    assert parsed.period == "112026"
    assert parsed.buyer_gstin == "20AAFCD1234K1Z5"
    assert len(parsed.entries) == 11
    row = next(e for e in parsed.entries if e.invoice_no == "SH-5520")
    assert row.taxable_value == Decimal("8000.00")
    assert row.total_tax == Decimal("1440.00")
    assert row.invoice_date.isoformat() == "2026-11-15"


@pytest.mark.parametrize("bad", [b"not json", b"[]", b'{"data": {}}',
                                 b'{"data": {"docdata": {"b2b": [{"ctin": "X", "inv": [{"inum": "1"}]}]}}}'])
def test_bad_json_gives_clear_error(bad: bytes) -> None:
    with pytest.raises(Gstr2bParseError):
        parse_gstr2b(bad)
