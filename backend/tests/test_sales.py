"""Ventes : taxes canadiennes, stock, numérotation, annulation, factures, rapports."""
from decimal import Decimal

import pytest

from app.taxes import compute_taxes
from tests.conftest import stock_of


@pytest.mark.parametrize("province, gst, pst, hst, total", [
    ("QC", "6.25", "12.47", "0.00", "143.71"),   # TPS 5 % + TVQ 9,975 %
    ("ON", "0.00", "0.00", "16.25", "141.24"),   # TVH 13 %
    ("NS", "0.00", "0.00", "17.50", "142.49"),   # TVH 14 % (depuis avril 2025)
    ("MB", "6.25", "8.75", "0.00", "139.99"),    # TPS + TVD 7 %
    ("AB", "6.25", "0.00", "0.00", "131.24"),    # TPS seulement
    (None, "0.00", "0.00", "0.00", "124.99"),    # export : sans taxe
])
def test_calcul_des_taxes(province, gst, pst, hst, total):
    t = compute_taxes(Decimal("124.99"), province)
    assert (t["gst"], t["pst"], t["hst"], t["total"]) == tuple(Decimal(x) for x in (gst, pst, hst, total))


async def test_vente_retire_le_stock_et_calcule_le_benefice(client, auth, bonanjo):
    r = await client.post("/api/sales", headers=await auth("vendeur"), json={
        "warehouse_code": "WPG", "province": "QC", "customer_name": "Julie Tremblay",
        "lines": [{"sku": "BONANJO-42", "quantity": 2}]})
    assert r.status_code == 201
    s = r.json()
    assert s["subtotal"] == "249.98" and s["total"] == "287.42"
    assert s["gross_profit"] is None              # le vendeur ne voit pas le bénéfice
    assert s["seller_name"] == "Vendeur"
    vu_par_gerant = (await client.get(f"/api/sales/{s['id']}", headers=await auth("gerant"))).json()
    assert vu_par_gerant["gross_profit"] == "159.98"   # 2 × (124,99 − 45,00)
    assert await stock_of(client, await auth("admin"), "BONANJO-42", "WPG") == 8


async def test_stock_insuffisant(client, auth, bonanjo):
    r = await client.post("/api/sales", headers=await auth("vendeur"), json={
        "warehouse_code": "WPG", "province": "ON", "lines": [{"sku": "BONANJO-43", "quantity": 6}]})
    assert r.status_code == 409 and "5 disponible" in r.json()["detail"]


async def test_numerotation_sans_trou(client, auth, bonanjo):
    h = await auth("vendeur")
    ok = {"warehouse_code": "WPG", "province": "MB", "lines": [{"sku": "BONANJO-42", "quantity": 1}]}
    first = (await client.post("/api/sales", headers=h, json=ok)).json()["number"]
    for _ in range(3):  # ventes refusées
        bad = {**ok, "lines": [{"sku": "BONANJO-42", "quantity": 999}]}
        assert (await client.post("/api/sales", headers=h, json=bad)).status_code == 409
    second = (await client.post("/api/sales", headers=h, json=ok)).json()["number"]
    assert int(second[-5:]) == int(first[-5:]) + 1


async def test_commande_kamershoes_jamais_enregistree_deux_fois(client, auth, bonanjo):
    body = {"warehouse_code": "WPG", "channel": "kamershoes", "external_ref": "ATK-0042",
            "province": "ON", "lines": [{"sku": "BONANJO-42", "quantity": 1}]}
    assert (await client.post("/api/sales", headers=await auth("admin"), json=body)).status_code == 201
    assert (await client.post("/api/sales", headers=await auth("admin"), json=body)).status_code == 409
    assert await stock_of(client, await auth("admin"), "BONANJO-42", "WPG") == 9


async def test_remise_reservee_au_gerant(client, auth, bonanjo):
    line = [{"sku": "BONANJO-42", "quantity": 1, "unit_price": "99.99"}]
    r = await client.post("/api/sales", headers=await auth("vendeur"), json={"province": "MB", "lines": line})
    assert r.status_code == 403
    r = await client.post("/api/sales", headers=await auth("gerant"), json={"province": "MB", "lines": line})
    assert r.status_code == 201 and r.json()["subtotal"] == "99.99"


async def test_annulation_remet_en_stock(client, auth, bonanjo):
    s = (await client.post("/api/sales", headers=await auth("vendeur"), json={
        "province": "ON", "lines": [{"sku": "BONANJO-42", "quantity": 3}]})).json()
    assert (await client.post(f"/api/sales/{s['id']}/cancel", headers=await auth("vendeur"), json={"reason": "test"})).status_code == 403
    r = await client.post(f"/api/sales/{s['id']}/cancel", headers=await auth("gerant"), json={"reason": "Client a changé d'avis"})
    assert r.json()["status"] == "cancelled"
    assert await stock_of(client, await auth("admin"), "BONANJO-42", "WPG") == 10
    again = await client.post(f"/api/sales/{s['id']}/cancel", headers=await auth("gerant"), json={"reason": "encore"})
    assert again.status_code == 409


async def test_facture_pdf_fr_et_en(client, auth, bonanjo):
    s = (await client.post("/api/sales", headers=await auth("vendeur"), json={
        "province": "QC", "lines": [{"sku": "BONANJO-42", "quantity": 1}]})).json()
    for lang in ("fr", "en"):
        r = await client.get(f"/api/sales/{s['id']}/invoice.pdf", headers=await auth("vendeur"), params={"lang": lang})
        assert r.status_code == 200 and r.content.startswith(b"%PDF")


async def test_rapport_exclut_annulations_et_separe_les_taxes(client, auth, bonanjo):
    h = await auth("gerant")
    await client.post("/api/sales", headers=h, json={"province": "ON", "lines": [{"sku": "BONANJO-42", "quantity": 2}]})
    cancelled = (await client.post("/api/sales", headers=h, json={"province": "ON", "lines": [{"sku": "BONANJO-43", "quantity": 1}]})).json()
    await client.post(f"/api/sales/{cancelled['id']}/cancel", headers=h, json={"reason": "test"})

    r = (await client.get("/api/reports/profit", headers=h)).json()
    assert r["sales_count"] == 1
    assert r["revenue"] == "249.98" and r["cost"] == "90.00" and r["gross_profit"] == "159.98"
    assert r["taxes_collected"] == "32.50"
    assert (await client.get("/api/reports/profit", headers=await auth("vendeur"))).status_code == 403


async def test_tableau_de_bord_cache_les_finances_au_vendeur(client, auth, bonanjo):
    d = (await client.get("/api/dashboard", headers=await auth("vendeur"))).json()
    assert d["month_profit"] is None and d["stock_value_cost"] is None
    d = (await client.get("/api/dashboard", headers=await auth("gerant"))).json()
    assert d["stock_units"] == 15 and d["stock_value_cost"] == "675.00"


async def test_couts_et_marges_masques_pour_vendeur_et_magasinier(client, auth, bonanjo):
    """Le vendeur et le magasinier ne reçoivent jamais les coûts ni les marges, même en appelant l'API directement."""
    r = await client.post("/api/sales", headers=await auth("vendeur"), json={
        "province": "MB", "lines": [{"sku": "BONANJO-42", "quantity": 1}],
    })
    assert r.status_code == 201, r.text
    sale = r.json()
    assert sale["gross_profit"] is None and sale["cost_total"] is None and sale["margin_percent"] is None
    assert sale["items"][0]["unit_cost"] is None and sale["items"][0]["line_profit"] is None

    for name in ("vendeur", "magasinier"):
        h = await auth(name)
        p = (await client.get("/api/products", headers=h)).json()["items"][0]
        assert p["cost_price"] is None and p["margin_percent"] is None
        assert (await client.get(f"/api/products/{p['id']}", headers=h)).json()["cost_price"] is None
        assert (await client.get("/api/sales", headers=h)).json()[0]["gross_profit"] is None
        assert (await client.get(f"/api/sales/{sale['id']}", headers=h)).json()["gross_profit"] is None

    # Le gérant, lui, voit tout
    h = await auth("gerant")
    assert (await client.get(f"/api/sales/{sale['id']}", headers=h)).json()["gross_profit"] == "79.99"
    assert (await client.get("/api/products", headers=h)).json()["items"][0]["cost_price"] == "45.00"
