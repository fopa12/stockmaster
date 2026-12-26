"""Synchronisation du stock de Winnipeg vers la boutique Kamershoes."""
import json

import pytest

from app.config import settings
from app.services import stock_push
from app.services.integration import sign

SECRET = "secret-partage-de-test"


@pytest.fixture
def sent(monkeypatch):
    """Active la synchronisation et capture les messages au lieu de les envoyer sur Internet."""
    monkeypatch.setattr(settings, "kamershoes_api_url", "https://boutique.test")
    monkeypatch.setattr(settings, "kamershoes_webhook_secret", SECRET)
    messages = []

    def fake_post(url, secret, payload):
        # le message est bien signé avec le secret partagé
        body = json.dumps(payload).encode()
        assert sign(secret, "1", body) == sign(SECRET, "1", body)
        messages.append((url, payload))
        return True, "ok"

    monkeypatch.setattr(stock_push, "_post", fake_post)
    return messages


async def _map(client, auth, ext_id, sku):
    r = await client.post("/api/integrations/kamershoes/mappings", headers=await auth("gerant"),
                          json={"external_variant_id": ext_id, "label": f"Article {ext_id}", "sku": sku})
    assert r.status_code == 201, r.text


def _items(messages):
    return {i["external_variant_id"]: i["available"] for _, p in messages for i in p["items"]}


async def test_association_envoie_le_stock_de_winnipeg(client, auth, bonanjo, sent):
    await _map(client, auth, "29", "BONANJO-42")
    assert sent[-1][0] == "https://boutique.test/integrations/stockmaster/stock"
    assert _items(sent[-1:]) == {"29": 10}


async def test_reception_a_winnipeg_met_le_site_a_jour(client, auth, bonanjo, sent):
    await _map(client, auth, "29", "BONANJO-42")
    sent.clear()
    r = await client.post("/api/stock/receive", headers=await auth("magasinier"), json={
        "warehouse_code": "WPG", "lines": [{"sku": "BONANJO-42", "quantity": 3}]})
    assert r.status_code == 200
    assert _items(sent) == {"29": 13}


async def test_reception_a_douala_ne_change_rien_sur_le_site(client, auth, bonanjo, sent):
    await _map(client, auth, "29", "BONANJO-42")
    sent.clear()
    await client.post("/api/stock/receive", headers=await auth("magasinier"), json={
        "warehouse_code": "DLA", "lines": [{"sku": "BONANJO-42", "quantity": 5}]})
    assert sent == []
    # ...mais le transfert de Douala vers Winnipeg, oui
    r = await client.post("/api/stock/transfer", headers=await auth("magasinier"), json={
        "from_warehouse": "DLA", "to_warehouse": "WPG", "lines": [{"sku": "BONANJO-42", "quantity": 5}]})
    assert r.status_code == 200
    assert _items(sent) == {"29": 15}


async def test_vente_et_annulation(client, auth, bonanjo, sent):
    await _map(client, auth, "29", "BONANJO-42")
    sent.clear()
    r = await client.post("/api/sales", headers=await auth("vendeur"), json={
        "province": "MB", "lines": [{"sku": "BONANJO-42", "quantity": 2}]})
    assert r.status_code == 201
    assert _items(sent) == {"29": 8}
    sent.clear()
    r = await client.post(f"/api/sales/{r.json()['id']}/cancel", headers=await auth("gerant"), json={"reason": "Test"})
    assert r.status_code == 200
    assert _items(sent) == {"29": 10}


async def test_article_non_associe_jamais_envoye(client, auth, bonanjo, sent):
    await client.post("/api/stock/receive", headers=await auth("admin"), json={
        "warehouse_code": "WPG", "lines": [{"sku": "BONANJO-43", "quantity": 1}]})
    assert sent == []


async def test_synchronisation_complete(client, auth, bonanjo, sent):
    await _map(client, auth, "29", "BONANJO-42")
    await _map(client, auth, "30", "BONANJO-43")
    sent.clear()
    r = await client.post("/api/integrations/kamershoes/stock-sync", headers=await auth("gerant"))
    assert r.status_code == 200 and r.json()["sent"] == 2
    assert _items(sent) == {"29": 10, "30": 5}
    # réservé au gérant et à l'administrateur
    r = await client.post("/api/integrations/kamershoes/stock-sync", headers=await auth("vendeur"))
    assert r.status_code == 403


async def test_sans_configuration_rien_n_est_envoye(client, auth, bonanjo, monkeypatch):
    monkeypatch.setattr(settings, "kamershoes_api_url", None)
    calls = []
    monkeypatch.setattr(stock_push, "_post", lambda *a: calls.append(a) or (True, "ok"))
    await _map(client, auth, "29", "BONANJO-42")
    await client.post("/api/stock/receive", headers=await auth("admin"), json={
        "warehouse_code": "WPG", "lines": [{"sku": "BONANJO-42", "quantity": 1}]})
    assert calls == []
    r = await client.post("/api/integrations/kamershoes/stock-sync", headers=await auth("gerant"))
    assert r.status_code == 409


async def test_panne_du_site_ne_bloque_pas_la_reception(client, auth, bonanjo, monkeypatch):
    monkeypatch.setattr(settings, "kamershoes_api_url", "https://boutique.test")
    monkeypatch.setattr(settings, "kamershoes_webhook_secret", SECRET)
    monkeypatch.setattr(stock_push, "_post", lambda *a: (False, "TimeoutError"))
    await _map(client, auth, "29", "BONANJO-42")
    r = await client.post("/api/stock/receive", headers=await auth("admin"), json={
        "warehouse_code": "WPG", "lines": [{"sku": "BONANJO-42", "quantity": 1}]})
    assert r.status_code == 200   # le stock de StockMaster est bien enregistré
