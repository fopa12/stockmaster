"""Intégration Kamershoes : signature, idempotence, correspondances, reprise après erreur, démo."""
import asyncio
import json
import time

import httpx
import pytest

from app.config import settings
from app.database import SessionLocal
from app.demo import build_demo
from app.main import app
from app.services.integration import sign
from tests.conftest import stock_of

SECRET = "secret-partage-de-test-kamershoes"


@pytest.fixture(autouse=True)
def secret(monkeypatch):
    monkeypatch.setattr(settings, "kamershoes_webhook_secret", SECRET)


def order(ref="ATK-0042", lines=None, **extra):
    return {"external_ref": ref, "province": "QC", "customer_name": "Julie Tremblay",
            "customer_email": "julie@example.com",
            "lines": lines or [{"external_variant_id": "501", "label": "Bonanjo · 42", "quantity": 2, "unit_price": "119.99"}],
            **extra}


async def send(client, payload, secret=SECRET, ts=None):
    body = json.dumps(payload).encode()
    ts = ts or str(int(time.time()))
    return await client.post("/api/integrations/kamershoes/orders", content=body, headers={
        "Content-Type": "application/json", "X-StockMaster-Timestamp": ts,
        "X-StockMaster-Signature": sign(secret, ts, body)})


async def map_variant(client, auth, external_id="501", sku="BONANJO-42", label="Bonanjo · 42"):
    r = await client.post("/api/integrations/kamershoes/mappings", headers=await auth("gerant"),
                          json={"external_variant_id": external_id, "label": label, "sku": sku})
    assert r.status_code == 201, r.text


# ---------- Sécurité ----------

async def test_signature_obligatoire(client, bonanjo):
    body = json.dumps(order()).encode()
    r = await client.post("/api/integrations/kamershoes/orders", content=body)
    assert r.status_code == 401
    assert (await send(client, order(), secret="mauvais-secret")).status_code == 401


async def test_message_trop_ancien_refuse(client, bonanjo):
    old = str(int(time.time()) - 3600)                      # rejeu d'un vieux message capturé
    assert (await send(client, order(), ts=old)).status_code == 401


async def test_corps_modifie_refuse(client, bonanjo):
    ts = str(int(time.time()))
    body = json.dumps(order()).encode()
    forged = body.replace(b'"quantity": 2', b'"quantity": 9')
    r = await client.post("/api/integrations/kamershoes/orders", content=forged, headers={
        "X-StockMaster-Timestamp": ts, "X-StockMaster-Signature": sign(SECRET, ts, body)})
    assert r.status_code == 401


async def test_non_configure(client, bonanjo, monkeypatch):
    monkeypatch.setattr(settings, "kamershoes_webhook_secret", None)
    assert (await send(client, order())).status_code == 503


# ---------- Fonctionnement ----------

async def test_commande_payee_retire_le_stock(client, auth, bonanjo):
    await map_variant(client, auth)
    r = await send(client, order())
    assert r.status_code == 200 and r.json()["status"] == "applied"
    h = await auth("gerant")
    sale = (await client.get(f"/api/sales/{r.json()['sale_id']}", headers=h)).json()
    assert sale["channel"] == "kamershoes" and sale["external_ref"] == "ATK-0042"
    assert sale["subtotal"] == "239.98"                      # prix payé sur le site, pas le prix catalogue
    assert sale["province"] == "QC" and sale["customer_email"] == "julie@example.com"
    assert await stock_of(client, h, "BONANJO-42", "WPG") == 8


async def test_meme_commande_envoyee_deux_fois(client, auth, bonanjo):
    await map_variant(client, auth)
    r1, r2 = await send(client, order()), await send(client, order())
    assert r1.json()["sale_id"] == r2.json()["sale_id"]
    assert await stock_of(client, await auth("admin"), "BONANJO-42", "WPG") == 8
    events = (await client.get("/api/integrations/kamershoes/events", headers=await auth("gerant"))).json()
    assert len(events) == 1


async def test_envois_simultanes_une_seule_vente(auth, bonanjo):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        await map_variant(c, auth)
        results = await asyncio.gather(*[send(c, order()) for _ in range(3)])
    assert {r.json()["sale_id"] for r in results if r.status_code == 200} and len({r.json().get("sale_id") for r in results}) == 1
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        assert await stock_of(c, await auth("admin"), "BONANJO-42", "WPG") == 8


async def test_sku_direct_sans_association(client, auth, bonanjo):
    lines = [{"external_variant_id": "777", "label": "Bonanjo 43", "quantity": 1, "unit_price": "124.99", "sku": "bonanjo-43"}]
    assert (await send(client, order(lines=lines))).json()["status"] == "applied"


async def test_article_inconnu_puis_association_et_relance(client, auth, bonanjo):
    r = await send(client, order())
    assert r.json()["status"] == "needs_mapping" and "Bonanjo · 42 (#501)" in r.json()["message"]
    h = await auth("gerant")
    assert await stock_of(client, h, "BONANJO-42", "WPG") == 10    # rien n'a bougé

    await map_variant(client, auth)
    ev = (await client.get("/api/integrations/kamershoes/events", headers=h)).json()[0]
    r = await client.post(f"/api/integrations/kamershoes/events/{ev['id']}/retry", headers=h)
    assert r.json()["status"] == "applied" and r.json()["sale_number"].startswith("SM-")
    assert await stock_of(client, h, "BONANJO-42", "WPG") == 8


async def test_stock_insuffisant_puis_reception_et_relance(client, auth, bonanjo):
    await map_variant(client, auth, "502", "BONANJO-43", "Bonanjo · 43")
    lines = [{"external_variant_id": "502", "label": "Bonanjo · 43", "quantity": 7, "unit_price": "124.99"}]
    r = await send(client, order(lines=lines))
    assert r.json()["status"] == "failed" and "Stock insuffisant" in r.json()["message"]

    h = await auth("admin")
    await client.post("/api/stock/receive", headers=h, json={"warehouse_code": "WPG", "lines": [{"sku": "BONANJO-43", "quantity": 5}]})
    ev = (await client.get("/api/integrations/kamershoes/events", headers=h)).json()[0]
    r = await client.post(f"/api/integrations/kamershoes/events/{ev['id']}/retry", headers=h)
    assert r.json()["status"] == "applied" and r.json()["attempts"] == 2
    assert await stock_of(client, h, "BONANJO-43", "WPG") == 3


async def test_vente_deja_saisie_a_la_main_est_reliee(client, auth, bonanjo):
    h = await auth("admin")
    await client.post("/api/sales", headers=h, json={"channel": "kamershoes", "external_ref": "ATK-0042",
                                                      "province": "QC", "lines": [{"sku": "BONANJO-42", "quantity": 2}]})
    await map_variant(client, auth)
    r = await send(client, order())
    assert r.json()["status"] == "applied"
    assert await stock_of(client, h, "BONANJO-42", "WPG") == 8      # pas retiré une deuxième fois


async def test_ecran_reserve_au_gerant(client, auth, bonanjo):
    for role in ("vendeur", "magasinier"):
        assert (await client.get("/api/integrations/kamershoes/events", headers=await auth(role))).status_code == 403
    s = (await client.get("/api/integrations/kamershoes/status", headers=await auth("gerant"))).json()
    assert s["configured"] is True and s["warehouse"] == "WPG"


# ---------- Démo ----------

async def test_simulation_seulement_en_demo(client, auth, bonanjo):
    assert (await client.post("/api/integrations/kamershoes/simulate", headers=await auth("admin"))).status_code == 404


async def test_demo_journal_et_simulation(client, auth, monkeypatch):
    monkeypatch.setattr(settings, "demo_mode", True)
    async with SessionLocal() as s:
        await build_demo(s)
    r = await client.post("/api/auth/login", data={"username": "demo@kamershoes.ca", "password": "Demo2026!"})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}

    st = (await client.get("/api/integrations/kamershoes/status", headers=h)).json()
    assert st["counts"]["applied"] > 10 and st["counts"]["needs_mapping"] == 1

    r = await client.post("/api/integrations/kamershoes/simulate", headers=h)
    assert r.status_code == 200 and r.json()["status"] == "applied"
    sale = (await client.get(f"/api/sales/{r.json()['sale_id']}", headers=h)).json()
    assert sale["channel"] == "kamershoes" and sale["external_ref"] == r.json()["external_ref"]

    # La commande « Sac Kribi · Cognac » se corrige depuis l'écran
    ev = (await client.get("/api/integrations/kamershoes/events", headers=h, params={"status_": "needs_mapping"})).json()[0]
    await client.post("/api/integrations/kamershoes/mappings", headers=h,
                      json={"external_variant_id": "399", "label": "Sac Kribi · Cognac", "sku": "SAC-KRIBI-TU"})
    assert (await client.post(f"/api/integrations/kamershoes/events/{ev['id']}/retry", headers=h)).json()["status"] == "applied"
