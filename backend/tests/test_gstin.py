import pytest

from app.utils.gstin import CHARSET, is_valid_gstin, make_gstin, state_code_of

VALID = ["27AAPFU0939F1ZV", "24AAACC1206D1ZM"]


@pytest.mark.parametrize("gstin", VALID)
def test_known_valid_gstins(gstin: str) -> None:
    assert is_valid_gstin(gstin)
    assert is_valid_gstin(gstin.lower())


@pytest.mark.parametrize("gstin", VALID)
def test_any_single_char_change_is_invalid(gstin: str) -> None:
    for i, original in enumerate(gstin):
        for replacement in CHARSET:
            if replacement == original:
                continue
            changed = gstin[:i] + replacement + gstin[i + 1:]
            assert not is_valid_gstin(changed), changed


@pytest.mark.parametrize("bad", ["", "27AAPFU0939F1Z", "27AAPFU0939F1ZV1", "27AAPFU0939F1Z-"])
def test_malformed(bad: str) -> None:
    assert not is_valid_gstin(bad)


def test_make_gstin_buyer() -> None:
    assert make_gstin("20", "AAFCD1234K") == "20AAFCD1234K1Z5"
    assert is_valid_gstin(make_gstin("36", "AAECR3456G"))


def test_state_code_of() -> None:
    assert state_code_of("27AAPFU0939F1ZV") == "27"
