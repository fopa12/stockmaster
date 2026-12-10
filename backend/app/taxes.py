"""
Taxes de vente canadiennes (taux 2026).
Source : ARC (GST/HST) et ministères des Finances provinciaux.
À vérifier chaque année : les taux changent parfois (ex. Nouvelle-Écosse 15 % -> 14 % en avril 2025).
"""
from decimal import ROUND_HALF_UP, Decimal

# province: (TPS/GST, TVP/TVQ/PST, TVH/HST)
TAX_RATES: dict[str, tuple[Decimal, Decimal, Decimal]] = {
    "AB": (Decimal("0.05"), Decimal("0"), Decimal("0")),
    "BC": (Decimal("0.05"), Decimal("0.07"), Decimal("0")),
    "MB": (Decimal("0.05"), Decimal("0.07"), Decimal("0")),
    "SK": (Decimal("0.05"), Decimal("0.06"), Decimal("0")),
    "QC": (Decimal("0.05"), Decimal("0.09975"), Decimal("0")),
    "ON": (Decimal("0"), Decimal("0"), Decimal("0.13")),
    "NB": (Decimal("0"), Decimal("0"), Decimal("0.15")),
    "NL": (Decimal("0"), Decimal("0"), Decimal("0.15")),
    "NS": (Decimal("0"), Decimal("0"), Decimal("0.14")),
    "PE": (Decimal("0"), Decimal("0"), Decimal("0.15")),
    "YT": (Decimal("0.05"), Decimal("0"), Decimal("0")),
    "NT": (Decimal("0.05"), Decimal("0"), Decimal("0")),
    "NU": (Decimal("0.05"), Decimal("0"), Decimal("0")),
}

PROVINCES = sorted(TAX_RATES)

PROVINCE_NAMES = {
    "AB": "Alberta", "BC": "Colombie-Britannique", "MB": "Manitoba", "NB": "Nouveau-Brunswick",
    "NL": "Terre-Neuve-et-Labrador", "NS": "Nouvelle-Écosse", "NT": "Territoires du Nord-Ouest",
    "NU": "Nunavut", "ON": "Ontario", "PE": "Île-du-Prince-Édouard", "QC": "Québec",
    "SK": "Saskatchewan", "YT": "Yukon",
}
CENT = Decimal("0.01")


def money(x: Decimal) -> Decimal:
    """Arrondi au cent, à la manière comptable (0,005 -> 0,01)."""
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


def compute_taxes(subtotal: Decimal, province: str | None) -> dict[str, Decimal]:
    """Sans province (vente hors Canada / export) : pas de taxe."""
    gst_r, pst_r, hst_r = TAX_RATES.get((province or "").upper(), (Decimal(0),) * 3)
    gst, pst, hst = money(subtotal * gst_r), money(subtotal * pst_r), money(subtotal * hst_r)
    return {"gst": gst, "pst": pst, "hst": hst, "total": money(subtotal + gst + pst + hst)}


def tax_labels(province: str | None, lang: str = "fr") -> dict[str, str]:
    """Noms des taxes tels qu'ils doivent apparaître sur la facture."""
    p = (province or "").upper()
    rates = TAX_RATES.get(p, (Decimal(0),) * 3)
    pst = f"{(rates[1] * 100).normalize():f}"
    hst = f"{(rates[2] * 100).normalize():f}"
    if lang == "en":
        return {"gst": "GST 5%", "pst": {"QC": "QST", "MB": "RST"}.get(p, "PST") + f" {pst}%",
                "hst": f"HST {hst}%"}
    return {"gst": "TPS 5 %", "pst": {"QC": "TVQ", "MB": "TVD"}.get(p, "TVP") + f" {pst.replace('.', ',')} %",
            "hst": f"TVH {hst} %"}
