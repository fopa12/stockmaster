"""Tailles selon la catégorie : pointures (EU -> US/CA) et ceintures (cm -> pouces)."""

SHOE_SIZES = ["38", "39", "40", "41", "42", "43", "44", "45", "46", "47"]
EU_TO_US = {
    "38": "5", "39": "6", "40": "7", "41": "8", "42": "9",
    "43": "10", "44": "11", "45": "12", "46": "13", "47": "14",
}

# Taille de ceinture : longueur en cm -> tour de taille en pouces (convention courante)
BELT_SIZES = ["80", "85", "90", "95", "100", "105", "110", "115", "120"]
BELT_CM_TO_IN = {
    "80": "32", "85": "34", "90": "36", "95": "38", "100": "40",
    "105": "42", "110": "44", "115": "46", "120": "48",
}

SIZES_BY_SYSTEM = {"shoe": SHOE_SIZES, "belt": BELT_SIZES, "none": []}


def eu_to_us(size_eu: str | None) -> str | None:
    if not size_eu:
        return None
    return EU_TO_US.get(size_eu.strip())


def second_size(size: str | None, system: str) -> str | None:
    """Équivalent nord-américain affiché à côté de la taille principale."""
    if not size:
        return None
    if system == "shoe":
        return EU_TO_US.get(size.strip())
    if system == "belt":
        return BELT_CM_TO_IN.get(size.strip())
    return None


def make_sku(product_code: str, size: str | None) -> str:
    """BONANJO + 42 -> BONANJO-42 ; sans taille -> BONANJO-TU (taille unique)."""
    code = product_code.strip().upper()
    return f"{code}-{size.strip()}" if size else f"{code}-TU"
