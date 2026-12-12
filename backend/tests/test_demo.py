"""Version de démonstration : configuration publique, données fictives, protections et remise à zéro."""
import pytest

from app.config import Settings, settings
from app.database import SessionLocal
from app.demo import DEMO_PASSWORD, build_demo


@pytest.fixture
def demo_on(monkeypatch):
    monkeypatch.setattr(settings, "demo_mode", True)
    monkeypatch.setattr(settings, "cron_secret", "secret-de-test-cron")


async def test_config_hors_demo(client):
    assert (await client.get("/api/config")).json() == {"demo": False}


async def test_refuse_de_vider_une_base_normale():
    async with SessionLocal() as s:
        with pytest.raises(RuntimeError):
            await build_demo(s)


async def test_remise_a_zero_introuvable_hors_demo(client):
    r = await client.get("/api/demo/reset", headers={"Authorization": "Bearer n-importe-quoi"})
    assert r.status_code == 404


async def test_donnees_de_demo_realistes(client, demo_on):
    async with SessionLocal() as s:
        result = await build_demo(s)
    assert result["products"] == 8 and result["sales"] > 20

    accounts = (await client.get("/api/config")).json()["accounts"]
    assert {a["label"] for a in accounts} == {"Administrateur", "Vendeur"}

    r = await client.post("/api/auth/login", data={"username": "demo@kamershoes.ca", "password": DEMO_PASSWORD})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    d = (await client.get("/api/dashboard", headers=h)).json()
    assert d["stock_units"] > 0 and float(d["month_revenue"]) >= 0 and d["recent_sales"]

    sales = (await client.get("/api/sales", headers=h)).json()
    numbers = sorted(int(s["number"][-5:]) for s in sales)
    assert numbers == list(range(1, len(numbers) + 1))          # numérotation continue
    assert any(s["status"] == "cancelled" for s in sales)
    types = {m["type"] for m in (await client.get("/api/stock/movements", headers=h, params={"limit": 500})).json()}
    assert {"purchase_in", "transfer_in", "sale_out", "return_in", "adjustment"} <= types


async def test_comptes_proteges_dans_la_demo(client, demo_on):
    async with SessionLocal() as s:
        await build_demo(s)
    r = await client.post("/api/auth/login", data={"username": "demo@kamershoes.ca", "password": DEMO_PASSWORD})
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert (await client.post("/api/users", headers=h, json={
        "email": "x@test.ca", "full_name": "Intrus", "password": "MotDePasse123"})).status_code == 403
    assert (await client.patch("/api/users/1", headers=h, json={"new_password": "Pirate12345"})).status_code == 403
    assert (await client.post("/api/auth/me/password", headers=h, json={
        "current_password": DEMO_PASSWORD, "new_password": "Pirate12345"})).status_code == 403
    # Mais on peut tout essayer d'autre, par exemple une vente
    r = await client.post("/api/sales", headers=h, json={"province": "QC", "lines": [{"sku": "PF-BEPANDA-TU", "quantity": 1}]})
    assert r.status_code == 201


async def test_remise_a_zero_par_la_tache_planifiee(client, demo_on):
    assert (await client.get("/api/demo/reset")).status_code == 401
    assert (await client.get("/api/demo/reset", headers={"Authorization": "Bearer faux"})).status_code == 401
    r1 = await client.get("/api/demo/reset", headers={"Authorization": "Bearer secret-de-test-cron"})
    r2 = await client.get("/api/demo/reset", headers={"Authorization": "Bearer secret-de-test-cron"})
    assert r1.status_code == r2.status_code == 200
    assert r1.json()["sales"] == r2.json()["sales"]                # toujours la même démo


@pytest.mark.parametrize("given, expected", [
    ("postgresql://u:p@ep-x-pooler.us-east-1.aws.neon.tech/neondb?sslmode=require&channel_binding=require",
     "postgresql+asyncpg://u:p@ep-x-pooler.us-east-1.aws.neon.tech/neondb?ssl=require"),
    ("postgres://u:p@aws-1-ca-central-1.pooler.supabase.com:6543/postgres?ssl=require",
     "postgresql+asyncpg://u:p@aws-1-ca-central-1.pooler.supabase.com:6543/postgres?ssl=require"),
    ("postgresql+asyncpg://u:p@127.0.0.1:5432/stockmaster", "postgresql+asyncpg://u:p@127.0.0.1:5432/stockmaster"),
])
def test_adresses_supabase_et_neon_acceptees(given, expected):
    s = Settings(database_url=given)
    assert s.database_url == expected
