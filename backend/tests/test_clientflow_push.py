"""Envoi des ventes directes au CRM ClientFlow."""
import json

import pytest

from app.config import settings
from app.services import clientflow_push

SALE = {"province": "MB", "customer_name": "Marc Dubois", "customer_email": "marc@exemple.ca",
        "lines": [{"sku": "BONANJO-42", "quantity": 2}]}


@pytest.fixture
def sent(monkeypatch):
    """Active l'envoi et capture les messages au lieu de les envoyer."""
    monkeypatch.setattr(settings, "clientflow_url", "https://crm.test/")
    monkeypatch.setattr(settings, "clientflow_webhook_secret", "secret-de-test")
    messages = []

    def fake_post(url, secret, payload):
        json.dumps(payload)  # le message doit pouvoir être converti en JSON
        messages.append((url, payload))
        return True, "ok"

    monkeypatch.setattr(clientflow_push, "_post", fake_post)
    return messages


async def _sell(client, auth, **changes):
    r = await client.post("/api/sales", headers=await auth("admin"), json=SALE | changes)
    assert r.status_code == 201, r.text
    return r.json()


async def test_vente_directe_envoyee(client, auth, bonanjo, sent):
    sale = await _sell(client, auth)
    [(url, message)] = sent
    assert url == "https://crm.test/api/integrations/stockmaster/orders"
    assert message["external_ref"] == sale["number"] and message["status"] == "paid"
    assert message["customer_email"] == "marc@exemple.ca"
    assert message["lines"] == [{"label": "Bonanjo · 42", "sku": "BONANJO-42", "quantity": 2, "unit_price": "124.99"}]
    assert "cost" not in json.dumps(message)  # ni coût ni marge


async def test_annulation_envoyee(client, auth, bonanjo, sent):
    sale = await _sell(client, auth)
    r = await client.post(f"/api/sales/{sale['id']}/cancel", headers=await auth("gerant"), json={"reason": "erreur"})
    assert r.status_code == 200
    assert [m["status"] for _, m in sent] == ["paid", "cancelled"]


async def test_commande_du_site_non_envoyee(client, auth, bonanjo, sent):
    await _sell(client, auth, channel="kamershoes", external_ref="ATK-0042")
    assert sent == []


async def test_demo_n_envoie_rien(client, auth, bonanjo, sent, monkeypatch):
    monkeypatch.setattr(settings, "demo_mode", True)
    await _sell(client, auth)
    assert sent == []


async def test_panne_du_crm_ne_bloque_pas_la_vente(client, auth, bonanjo, monkeypatch):
    monkeypatch.setattr(settings, "clientflow_url", "http://127.0.0.1:9")  # personne ne répond ici
    monkeypatch.setattr(settings, "clientflow_webhook_secret", "secret-de-test")
    sale = await _sell(client, auth)
    url = f"/api/sales/{sale['id']}/sync-clientflow"
    assert (await client.post(url, headers=await auth("gerant"))).status_code == 502


async def test_renvoi_manuel(client, auth, bonanjo, sent):
    sale = await _sell(client, auth)
    url = f"/api/sales/{sale['id']}/sync-clientflow"
    assert (await client.post(url, headers=await auth("gerant"))).status_code == 200
    assert len(sent) == 2
    assert (await client.post(url, headers=await auth("vendeur"))).status_code == 403
