"""Export signé et anonyme pour DataVision."""
import json
import time

import pytest

from app.config import settings
from app.services.integration import sign

URL = "/api/integrations/datavision/export"
SECRET = "secret-de-test-datavision"


@pytest.fixture(autouse=True)
def link(monkeypatch):
    monkeypatch.setattr(settings, "datavision_secret", SECRET)
    monkeypatch.setattr(settings, "customer_key_secret", "cle-de-test-clients")


async def ask(client, body, secret=SECRET, age=0):
    raw, stamp = json.dumps(body).encode(), str(int(time.time()) - age)
    return await client.post(URL, content=raw, headers={
        "X-DataVision-Timestamp": stamp, "X-DataVision-Signature": sign(secret, stamp, raw)})


async def sell(client, headers, email):
    r = await client.post("/api/sales", headers=headers, json={
        "warehouse_code": "WPG", "province": "MB", "customer_name": "Marie Gagnon", "customer_email": email,
        "lines": [{"sku": "BONANJO-42", "quantity": 1}]})
    assert r.status_code == 201, r.text
    return r.json()


async def test_unsigned_old_or_forged_request_refused(client):
    assert (await client.post(URL, json={"kind": "sales"})).status_code == 401
    assert (await ask(client, {"kind": "sales"}, secret="autre")).status_code == 401
    assert (await ask(client, {"kind": "sales"}, age=600)).status_code == 401
    assert (await ask(client, {"kind": "users"})).status_code == 422


@pytest.mark.parametrize("name,value", [("datavision_secret", None), ("customer_key_secret", None), ("demo_mode", True)])
async def test_closed_when_not_configured_or_demo(client, monkeypatch, name, value):
    monkeypatch.setattr(settings, name, value)
    assert (await ask(client, {"kind": "sales"})).status_code == 503


async def test_products_and_stock(client, bonanjo):
    products = (await ask(client, {"kind": "products"})).json()
    assert products["next_cursor"] is None
    item = next(p for p in products["items"] if p["sku"] == "BONANJO-42")
    assert item["model_code"] == "BONANJO" and item["cost_price"] and item["sale_price"]
    stock = (await ask(client, {"kind": "stock"})).json()["items"]
    assert any(r["sku"] == "BONANJO-42" and r["warehouse"] == "WPG" for r in stock)


async def test_sales_are_anonymous_but_same_customer_is_recognised(client, auth, bonanjo):
    headers = await auth("gerant")
    first = await sell(client, headers, "marie@test.ca")
    await sell(client, headers, "Marie@TEST.ca")
    await sell(client, headers, None)
    r = await ask(client, {"kind": "sales"})
    assert "marie" not in r.text.lower() and "gagnon" not in r.text.lower() and "@" not in r.text
    a, b, c = r.json()["items"]
    assert a["customer_key"] == b["customer_key"] and len(a["customer_key"]) == 64
    assert c["customer_key"] is None
    assert a["sale_ref"] == first["number"] and a["channel"] == "store" and a["lines"][0]["line_no"] == 1


async def test_cancelled_sale_and_pages(client, auth, bonanjo, monkeypatch):
    monkeypatch.setattr("app.services.datavision_export.PAGE", 1)
    headers = await auth("gerant")
    first = await sell(client, headers, None)
    await sell(client, headers, None)
    await client.post(f"/api/sales/{first['id']}/cancel", headers=headers, json={"reason": "erreur de taille"})
    one = (await ask(client, {"kind": "sales"})).json()
    two = (await ask(client, {"kind": "sales", "cursor": one["next_cursor"]})).json()
    assert one["items"][0]["status"] == "cancelled" and two["items"][0]["status"] == "confirmed"
