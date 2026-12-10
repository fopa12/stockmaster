"""Facture PDF bilingue (fpdf2)."""
from pathlib import Path

from fpdf import FPDF

from app.config import settings
from app.schemas_sales import SaleOut
from app.taxes import tax_labels

FLAG = Path(__file__).parent / "assets" / "canada_flag.png"
GOLD = (176, 138, 58)       # or du logo Kamershoes
GOLD_LIGHT = (247, 241, 226)

TEXT = {
    "fr": {
        "invoice": "FACTURE", "cancelled": "ANNULÉE", "no": "N°", "date": "Date", "ref": "Réf. commande",
        "client": "Client", "province": "Province", "item": "Article", "size": "Taille",
        "qty": "Qté", "price": "Prix unit.", "amount": "Montant", "subtotal": "Sous-total",
        "total": "TOTAL", "taxno": "N° TPS/TVH", "thanks": "Merci pour votre confiance !",
        "export": "Vente hors Canada : aucune taxe canadienne",
    },
    "en": {
        "invoice": "INVOICE", "cancelled": "CANCELLED", "no": "No.", "date": "Date", "ref": "Order ref.",
        "client": "Customer", "province": "Province", "item": "Item", "size": "Size",
        "qty": "Qty", "price": "Unit price", "amount": "Amount", "subtotal": "Subtotal",
        "total": "TOTAL", "taxno": "GST/HST No.", "thanks": "Thank you for your business!",
        "export": "Sale outside Canada: no Canadian tax",
    },
}


def _money(x, lang):
    s = f"{x:,.2f}"
    return f"{s.replace(',', ' ').replace('.', ',')} $" if lang == "fr" else f"${s}"


def _safe(s: str | None) -> str:
    """Les polices de base du PDF ne connaissent que le latin-1."""
    return (s or "").encode("latin-1", "replace").decode("latin-1")


def build_invoice_pdf(sale: SaleOut, lang: str = "fr") -> bytes:
    t = TEXT[lang]
    pdf = FPDF(format="Letter")
    pdf.set_auto_page_break(True, margin=20)
    pdf.add_page()

    # En-tête : logo à gauche, coordonnées au centre, drapeau à droite
    top = pdf.get_y()
    text_x = pdf.l_margin
    logo = Path(settings.logo_path)
    if logo.is_file():
        info = pdf.image(str(logo), x=pdf.l_margin, y=top, h=30)
        text_x = pdf.l_margin + info.rendered_width + 6   # largeur réelle du logo + marge
    if FLAG.is_file():
        pdf.image(str(FLAG), x=pdf.w - pdf.r_margin - 20, y=top + 2, w=20)

    pdf.set_xy(text_x, top + 5)
    pdf.set_font("Helvetica", "B", 18)
    pdf.set_text_color(*GOLD)
    pdf.cell(0, 9, _safe(settings.company_name), new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(60, 60, 60)
    pdf.set_font("Helvetica", "", 10)
    lines = [l.strip() for l in settings.company_address.split("|")]
    if settings.gst_number:
        lines.append(f"{t['taxno']} : {settings.gst_number}")
    for line in lines:
        pdf.set_x(text_x)
        pdf.cell(0, 5, _safe(line), new_x="LMARGIN", new_y="NEXT")
    pdf.set_text_color(0, 0, 0)

    # Filet doré sous l'en-tête
    pdf.set_y(max(pdf.get_y(), top + 32))
    pdf.set_draw_color(*GOLD)
    pdf.set_line_width(0.6)
    pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
    pdf.set_line_width(0.2)
    pdf.set_draw_color(0, 0, 0)

    # Titre + infos facture
    pdf.ln(5)
    pdf.set_font("Helvetica", "B", 16)
    title = t["invoice"] + (f"  -  {t['cancelled']}" if sale.status.value == "cancelled" else "")
    pdf.cell(0, 9, _safe(title), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    info = [(t["no"], sale.number), (t["date"], sale.created_at.strftime("%Y-%m-%d"))]
    if sale.external_ref:
        info.append((t["ref"], sale.external_ref))
    if sale.customer_name:
        info.append((t["client"], sale.customer_name))
    if sale.province:
        info.append((t["province"], sale.province))
    for label, value in info:
        pdf.cell(35, 5, _safe(label), new_x="RIGHT")
        pdf.cell(0, 5, _safe(value), new_x="LMARGIN", new_y="NEXT")

    # Tableau des articles
    pdf.ln(5)
    widths = [80, 22, 15, 35, 0]
    pdf.set_font("Helvetica", "B", 10)
    pdf.set_fill_color(*GOLD_LIGHT)
    for w, h, a in zip(widths, [t["item"], t["size"], t["qty"], t["price"], t["amount"]], "LCCRR"):
        pdf.cell(w, 8, _safe(h), border="B", align=a, fill=True)
    pdf.ln()
    pdf.set_font("Helvetica", "", 10)
    for it in sale.items:
        pdf.cell(widths[0], 7, _safe(it.product_name))
        pdf.cell(widths[1], 7, _safe(it.size_eu or "-"), align="C")
        pdf.cell(widths[2], 7, str(it.quantity), align="C")
        pdf.cell(widths[3], 7, _safe(_money(it.unit_price, lang)), align="R")
        pdf.cell(widths[4], 7, _safe(_money(it.line_total, lang)), align="R", new_x="LMARGIN", new_y="NEXT")

    # Totaux
    pdf.ln(3)
    labels = tax_labels(sale.province, lang)
    rows = [(t["subtotal"], sale.subtotal)]
    for key in ("gst", "pst", "hst"):
        if getattr(sale, key) > 0:
            rows.append((labels[key], getattr(sale, key)))
    x = pdf.l_margin + 100
    for label, value in rows:
        pdf.set_x(x)
        pdf.cell(52, 6, _safe(label), align="R")
        pdf.cell(0, 6, _safe(_money(value, lang)), align="R", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "B", 12)
    pdf.set_x(x)
    pdf.cell(52, 9, t["total"], align="R", border="T")
    pdf.cell(0, 9, _safe(_money(sale.total, lang) + " CAD"), align="R", border="T", new_x="LMARGIN", new_y="NEXT")

    pdf.ln(8)
    pdf.set_font("Helvetica", "I", 9)
    if not sale.province:
        pdf.cell(0, 5, _safe(t["export"]), new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 5, _safe(t["thanks"]), align="C")
    return bytes(pdf.output())
