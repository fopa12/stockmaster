"""
Préparation des tests.
- Les tests utilisent une base SÉPARÉE (TEST_DATABASE_URL), jamais ta vraie base :
  elle est vidée avant chaque test. Par sécurité, son nom doit se terminer par « _test ».
- Chaque test démarre avec : 2 entrepôts, 6 catégories, 4 comptes (admin, gérant, vendeur, magasinier).
"""
import os

from pathlib import Path

from dotenv import dotenv_values

# Ordre de recherche : variable d'environnement (GitHub), puis ligne TEST_DATABASE_URL du fichier .env
ENV_FILE = Path(__file__).resolve().parent.parent / ".env"
TEST_DB = os.environ.get("TEST_DATABASE_URL") or dotenv_values(ENV_FILE).get("TEST_DATABASE_URL")
if not TEST_DB:
    raise RuntimeError("Ajoute TEST_DATABASE_URL=...stockmaster_test dans backend/.env (voir .env.example)")
if not TEST_DB.split("?")[0].rstrip("/").endswith("_test"):
    raise RuntimeError("Par sécurité, la base de test doit se terminer par _test (ex. stockmaster_test)")
os.environ["DATABASE_URL"] = TEST_DB  # avant d'importer l'application
os.environ["SECRET_KEY"] = "cle-de-test-uniquement-jamais-en-production-0123456789"
os.environ["CLIENTFLOW_URL"] = ""  # les ventes de test ne partent jamais vers le vrai CRM

import httpx  # noqa: E402
import pytest  # noqa: E402
import pytest_asyncio  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.database import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base, Category, Role, User, Warehouse  # noqa: E402
from app.security import hash_password  # noqa: E402
from app.seed import CATEGORIES, WAREHOUSES  # noqa: E402

PASSWORD = "MotDePasse123"
PASSWORD_HASH = hash_password(PASSWORD)  # bcrypt est lent exprès : on ne hache qu'une fois
USERS = {
    "admin": Role.ADMIN,
    "gerant": Role.MANAGER,
    "vendeur": Role.SELLER,
    "magasinier": Role.STOREKEEPER,
}


@pytest_asyncio.fixture(scope="session", autouse=True)
async def schema():
    """Crée les tables une fois pour toute la session de tests."""
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()


@pytest_asyncio.fixture(autouse=True)
async def clean_db():
    """Base remise à zéro avant chaque test : les tests ne dépendent pas les uns des autres."""
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    async with engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    async with SessionLocal() as s:
        s.add_all([Warehouse(**w) for w in WAREHOUSES])
        s.add_all([Category(**c) for c in CATEGORIES])
        s.add_all([
            User(email=f"{name}@test.ca", full_name=name.capitalize(), role=role,
                 hashed_password=PASSWORD_HASH)
            for name, role in USERS.items()
        ])
        await s.commit()


@pytest_asyncio.fixture
async def client():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        yield c


@pytest_asyncio.fixture
async def auth(client):
    """auth("vendeur") -> en-têtes de connexion pour ce compte."""
    cache = {}

    async def login(name: str) -> dict:
        if name not in cache:
            r = await client.post("/api/auth/login", data={"username": f"{name}@test.ca", "password": PASSWORD})
            assert r.status_code == 200, r.text
            cache[name] = {"Authorization": f"Bearer {r.json()['access_token']}"}
        return cache[name]

    return login


@pytest_asyncio.fixture
async def category_id(client, auth):
    """category_id("Mocassins") -> id de la catégorie."""
    r = await client.get("/api/categories", headers=await auth("admin"))
    ids = {c["name"]: c["id"] for c in r.json()}
    return lambda name: ids[name]


@pytest_asyncio.fixture
async def bonanjo(client, auth, category_id):
    """Un mocassin Bonanjo (41 à 45), 10 paires de 42 et 5 de 43 à Winnipeg."""
    r = await client.post("/api/products", headers=await auth("admin"), json={
        "code": "BONANJO", "name": "Bonanjo", "category_id": category_id("Mocassins"),
        "cost_price": "45.00", "sale_price": "124.99", "sizes_eu": ["41", "42", "43", "44", "45"],
    })
    assert r.status_code == 201, r.text
    r = await client.post("/api/stock/receive", headers=await auth("admin"), json={
        "warehouse_code": "WPG", "lines": [{"sku": "BONANJO-42", "quantity": 10}, {"sku": "BONANJO-43", "quantity": 5}],
    })
    assert r.status_code == 200, r.text
    return r


async def stock_of(client, headers, sku: str, warehouse: str) -> int:
    """Quantité en stock d'un SKU dans un entrepôt."""
    r = await client.get("/api/products", headers=headers, params={"q": sku.split("-")[0]})
    for p in r.json()["items"]:
        for v in p["variants"]:
            if v["sku"] == sku:
                return next((s["quantity"] for s in v["stock"] if s["warehouse_code"] == warehouse), 0)
    raise AssertionError(f"{sku} introuvable")
