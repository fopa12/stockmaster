"""Mouvements de stock : réceptions, transferts, inventaires, concurrence."""
import asyncio

import httpx

from app.main import app
from tests.conftest import stock_of


async def test_reception_et_journal(client, auth, bonanjo):
    h = await auth("magasinier")
    assert await stock_of(client, h, "BONANJO-42", "WPG") == 10
    journal = (await client.get("/api/stock/movements", headers=h, params={"sku": "BONANJO-42"})).json()
    assert journal[0]["type"] == "purchase_in" and journal[0]["quantity"] == 10


async def test_transfert_douala_vers_winnipeg(client, auth, bonanjo):
    h = await auth("magasinier")
    await client.post("/api/stock/receive", headers=h, json={"warehouse_code": "DLA", "lines": [{"sku": "BONANJO-44", "quantity": 8}]})
    r = await client.post("/api/stock/transfer", headers=h, json={
        "from_warehouse": "DLA", "to_warehouse": "WPG", "lines": [{"sku": "BONANJO-44", "quantity": 6}]})
    assert r.status_code == 200
    assert await stock_of(client, h, "BONANJO-44", "DLA") == 2
    assert await stock_of(client, h, "BONANJO-44", "WPG") == 6


async def test_transfert_tout_ou_rien(client, auth, bonanjo):
    """Si une ligne échoue, aucune ligne n'est enregistrée."""
    h = await auth("admin")
    r = await client.post("/api/stock/transfer", headers=h, json={
        "from_warehouse": "WPG", "to_warehouse": "DLA",
        "lines": [{"sku": "BONANJO-42", "quantity": 3}, {"sku": "BONANJO-43", "quantity": 99}]})
    assert r.status_code == 409
    assert await stock_of(client, h, "BONANJO-42", "WPG") == 10


async def test_inventaire_enregistre_l_ecart(client, auth, bonanjo):
    h = await auth("magasinier")
    r = await client.post("/api/stock/adjust", headers=h, json={
        "warehouse_code": "WPG", "sku": "BONANJO-42", "counted_quantity": 7, "reason": "Inventaire mensuel"})
    assert "-3" in r.json()["message"]
    assert await stock_of(client, h, "BONANJO-42", "WPG") == 7


async def test_vendeur_ne_touche_pas_au_stock(client, auth, bonanjo):
    r = await client.post("/api/stock/receive", headers=await auth("vendeur"),
                          json={"warehouse_code": "WPG", "lines": [{"sku": "BONANJO-42", "quantity": 1}]})
    assert r.status_code == 403


async def test_alertes_de_stock(client, auth, bonanjo):
    alerts = (await client.get("/api/stock/alerts", headers=await auth("vendeur"), params={"warehouse_code": "WPG"})).json()
    skus = {a["sku"] for a in alerts}
    assert "BONANJO-41" in skus and "BONANJO-42" not in skus


async def test_deux_sorties_simultanees_pas_de_stock_negatif(auth, bonanjo):
    """Deux personnes prennent 8 paires en même temps alors qu'il y en a 10 : une seule réussit."""
    h = await auth("admin")

    async def take():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
            return await c.post("/api/stock/transfer", headers=h, json={
                "from_warehouse": "WPG", "to_warehouse": "DLA", "lines": [{"sku": "BONANJO-42", "quantity": 8}]})

    r1, r2 = await asyncio.gather(take(), take())
    assert sorted([r1.status_code, r2.status_code]) == [200, 409]
