"""Choose the buyer GSTIN and state code for one reconciliation run. Plain code, no LLM."""

import re

_GSTIN_SHAPE = re.compile(r"^\d{2}[0-9A-Z]{13}$")
_STATE_CODE = re.compile(r"^\d{2}$")


class BuyerInputError(ValueError):
    pass


def _clean(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    return text or None


def looks_like_gstin(value: str | None) -> bool:
    """15 characters, state-code digits first. Checksum is checked later, during validation."""
    return bool(value and _GSTIN_SHAPE.fullmatch(value))


def resolve_buyer(
    file_gstin: str | None,
    override_gstin: str | None = None,
    override_state: str | None = None,
) -> tuple[str | None, str | None]:
    """Return (buyer_gstin, buyer_state_code).

    GSTIN prefers the upload override, then the GSTIN parsed from GSTR-2B.
    State prefers the upload override. Otherwise it is the first two characters of a GSTIN-shaped
    value. None means validate_and_match should fall back to settings.BUYER_STATE_CODE.
    """
    override_gstin = _clean(override_gstin)
    override_state = _clean(override_state)
    file_gstin = _clean(file_gstin)

    if override_gstin is not None:
        gstin = override_gstin.upper().replace(" ", "")
        if not looks_like_gstin(gstin):
            raise BuyerInputError("buyer_gstin does not look like a GSTIN (15 characters, state code first)")
    elif file_gstin is not None:
        gstin = file_gstin.upper().replace(" ", "")
        if len(gstin) > 15:
            gstin = None
    else:
        gstin = None

    if override_state is not None:
        if not _STATE_CODE.fullmatch(override_state):
            raise BuyerInputError("buyer_state_code must be a 2-digit state code")
        state = override_state
    elif looks_like_gstin(gstin):
        state = gstin[:2]
    else:
        state = None
    return gstin, state
