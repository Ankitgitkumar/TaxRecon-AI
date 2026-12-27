"""GSTIN checksum utilities (mod-36 algorithm used by the GST portal)."""

CHARSET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def calculate_checksum(first_14: str) -> str:
    total = 0
    for i, ch in enumerate(first_14.upper()):
        product = CHARSET.index(ch) * (1 if i % 2 == 0 else 2)
        total += product // 36 + product % 36
    return CHARSET[(36 - total % 36) % 36]


def make_gstin(state_code: str, pan: str, entity: str = "1") -> str:
    first_14 = f"{state_code}{pan}{entity}Z"
    return first_14 + calculate_checksum(first_14)


def is_valid_gstin(gstin: str) -> bool:
    if not gstin or len(gstin) != 15:
        return False
    g = gstin.upper()
    if any(c not in CHARSET for c in g):
        return False
    return calculate_checksum(g[:14]) == g[14]


def state_code_of(gstin: str) -> str:
    """First two characters of a GSTIN are the state code."""
    return (gstin or "")[:2]
