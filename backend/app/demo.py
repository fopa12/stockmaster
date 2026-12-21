"""
Données de démonstration : une version réaliste de Kamershoes Canada, entièrement fictive.
- Utilisée uniquement quand DEMO_MODE=true (la base est VIDÉE avant d'être remplie).
- Lancer à la main :  python -m app.demo
- En ligne : remise à zéro automatique chaque nuit (tâche planifiée Vercel -> /api/demo/reset).
Les dates sont relatives à aujourd'hui : la démo a toujours l'air « vivante ».
"""
import asyncio
import random
from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import SessionLocal
from app.models import (
    Base, Category, IntegrationEvent, IntegrationMapping, MovementType, Product, ProductVariant, Role, SaleStatus,
    StockMovement, User, Warehouse,
)
from app.schemas_sales import SaleIn
from app.security import hash_password
from app.seed import CATEGORIES, WAREHOUSES
from app.services.sales import record_sale
from app.services.stock import apply_movement
from app.sizes import second_size

# Comptes affichés publiquement sur l'écran de connexion de la démo
DEMO_PASSWORD = "Demo2026!"
DEMO_USERS = [
    {"email": "demo@kamershoes.ca", "full_name": "Admin Démo", "role": Role.ADMIN, "public": True},
    {"email": "vendeuse.demo@kamershoes.ca", "full_name": "Awa Ngono", "role": Role.SELLER, "public": True},
    {"email": "magasinier.demo@kamershoes.ca", "full_name": "Paul Etoa", "role": Role.STOREKEEPER, "public": False},
]

SHOE = ["39", "40", "41", "42", "43", "44"]
PRODUCTS = [
    # code, nom, nom anglais, catégorie, coût, prix, tailles
    ("BONANJO", "Bonanjo", "Bonanjo", "Mocassins", "45.00", "129.99", SHOE[1:] + ["45"]),
    ("AKWA", "Akwa", "Akwa", "Mocassins", "48.00", "139.99", SHOE[1:] + ["45"]),
    ("BONAPRISO", "Bonapriso", "Bonapriso", "Mocassins", "52.00", "149.99", SHOE[2:] + ["45"]),
    ("DEIDO", "Deido", "Deido", "Babouches", "22.00", "69.99", SHOE),
    ("LIMBE", "Limbé", "Limbe", "Sandales", "25.00", "79.99", SHOE),
    ("SAC-KRIBI", "Sac Kribi", "Kribi bag", "Sacs de luxe", "70.00", "219.99", []),
    ("CEINT-BALI", "Ceinture Bali", "Bali belt", "Ceintures", "18.00", "59.99", ["85", "90", "95", "100", "105"]),
    ("PF-BEPANDA", "Portefeuille Bepanda", "Bepanda wallet", "Portefeuilles & porte-cartes", "14.00", "49.99", []),
]

CUSTOMERS = [
    "Julie Tremblay", "Marc Gagnon", "Aminata Diallo", "Kevin Roy", "Sophie Côté", "David Nguyen",
    "Fatou Ndiaye", "Olivier Bouchard", "Grace Mbarga", "Ryan Smith", "Chloé Lavoie", "Samuel Kamga",
    "Émilie Fortin", "Jean-Paul Essomba", "Priya Patel", "Nathalie Girard", "Thomas Martin", "Inès Moreau",
]
PROVINCES = ["MB"] * 6 + ["ON"] * 5 + ["QC"] * 5 + ["AB"] * 2 + ["BC"] * 2 + ["NS", "SK", None]


async def _at(session: AsyncSession, reference: str, when: datetime):
    await session.execute(update(StockMovement).where(StockMovement.reference == reference).values(created_at=when))


async def build_demo(session: AsyncSession) -> dict:
    if not settings.demo_mode:
        raise RuntimeError("Refusé : DEMO_MODE n'est pas activé, cette base n'est pas une base de démo.")

    rng = random.Random(2026)  # même « hasard » à chaque remise à zéro
    tz = ZoneInfo(settings.business_timezone)
    today = datetime.now(tz).replace(hour=10, minute=0, second=0, microsecond=0)

    def day(n_days_ago: int, hour: int | None = None) -> datetime:
        return today - timedelta(days=n_days_ago) + timedelta(hours=(hour or rng.randint(0, 9)), minutes=rng.randint(0, 59))

    # 1) Base vide
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    await session.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))

    # 2) Référentiels et comptes
    session.add_all([Warehouse(**w) for w in WAREHOUSES])
    session.add_all([Category(**c) for c in CATEGORIES])
    pw = hash_password(DEMO_PASSWORD)
    users = [User(email=u["email"], full_name=u["full_name"], role=u["role"], hashed_password=pw) for u in DEMO_USERS]
    session.add_all(users)
    await session.flush()
    admin, seller, storekeeper = users
    cats = {c.name: c for c in (await session.scalars(select(Category))).all()}
    whs = {w.code: w for w in (await session.scalars(select(Warehouse))).all()}

    # 3) Catalogue
    variants: dict[str, list[ProductVariant]] = {}
    for code, name, name_en, cat, cost, price, sizes in PRODUCTS:
        p = Product(code=code, name=name, name_en=name_en, category_id=cats[cat].id,
                    cost_price=Decimal(cost), sale_price=Decimal(price),
                    description=f"{name} · fait main à Douala, Cameroun.")
        for s in sizes or [None]:
            p.variants.append(ProductVariant(sku=f"{code}-{s}" if s else f"{code}-TU", size_eu=s,
                                             size_us=second_size(s, cats[cat].size_system), reorder_level=2))
        session.add(p)
        await session.flush()
        variants[code] = p.variants

    # 3 bis) Correspondances avec les articles du site Kamershoes (identifiants de variantes du site)
    ext_ids: dict[int, str] = {}
    colors = {"SAC-KRIBI": "Noir", "PF-BEPANDA": "Marron"}
    n = 300
    for (code, name, *_rest) in PRODUCTS:
        for v in variants[code]:
            n += 1
            label = f"{name} · {v.size_eu}" if v.size_eu else f"{name} · {colors.get(code, 'Unique')}"
            session.add(IntegrationMapping(source="kamershoes", external_variant_id=str(n), label=label, variant_id=v.id))
            ext_ids[v.id] = (str(n), label)
    await session.flush()

    # 4) Production à l'atelier, puis envois vers Winnipeg
    for batch, ago in (("PROD-A", 45), ("PROD-B", 24)):
        for vs in variants.values():
            for v in vs:
                await apply_movement(session, variant=v, warehouse=whs["DLA"], type=MovementType.PURCHASE_IN,
                                     quantity=rng.randint(3, 7), reference=batch, user_id=storekeeper.id,
                                     note="Production terminée à l'atelier")
        await _at(session, batch, day(ago, 2))

    for envoi, ago, share in (("ENVOI-01", 40, 0.6), ("ENVOI-02", 20, 0.5)):
        for vs in variants.values():
            for v in vs:
                lvl_qty = (await session.execute(text(
                    "SELECT quantity - reserved FROM stock_levels WHERE variant_id=:v AND warehouse_id=:w"),
                    {"v": v.id, "w": whs["DLA"].id})).scalar() or 0
                qty = int(lvl_qty * share)
                if qty > 0:
                    await apply_movement(session, variant=v, warehouse=whs["DLA"], type=MovementType.TRANSFER_OUT,
                                         quantity=-qty, reference=envoi, user_id=storekeeper.id)
                    await apply_movement(session, variant=v, warehouse=whs["WPG"], type=MovementType.TRANSFER_IN,
                                         quantity=qty, reference=envoi, user_id=storekeeper.id)
        await _at(session, envoi, day(ago, 3))
    await session.flush()

    # 5) Ventes des 30 derniers jours (boutique et site Kamershoes), dans l'ordre chronologique
    weights = {"BONANJO": 6, "AKWA": 5, "BONAPRISO": 3, "DEIDO": 4, "LIMBE": 3, "SAC-KRIBI": 2, "CEINT-BALI": 3, "PF-BEPANDA": 3}
    codes = list(weights)
    sales_made, atk = [], 1040
    now = datetime.now(tz)
    for ago in range(29, -1, -1):
        # Heures croissantes dans la journée (les numéros suivent l'ordre chronologique), jamais dans le futur
        minutes = sorted(rng.randint(0, 9 * 60) for _ in range(rng.choice([0, 1, 1, 2, 2, 3])))
        for m in minutes:
            when = min(today - timedelta(days=ago) + timedelta(minutes=m), now - timedelta(minutes=5))
            lines = {}
            for code in rng.choices(codes, weights=[weights[c] for c in codes], k=rng.choice([1, 1, 1, 2])):
                v = rng.choice(variants[code])
                lines[v.sku] = {"sku": v.sku, "quantity": 1}
            online = rng.random() < 0.55
            if online:
                atk += 1
            data = SaleIn(
                warehouse_code="WPG", channel="kamershoes" if online else "store",
                external_ref=f"ATK-{atk:04d}" if online else None,
                province=rng.choice(PROVINCES), customer_name=rng.choice(CUSTOMERS),
                lines=list(lines.values()),
            )
            try:
                async with session.begin_nested():  # une vente refusée (rupture) n'annule pas le reste
                    sale = await record_sale(session, data, seller if not online else admin, at=when)
                sales_made.append(sale)
            except HTTPException:
                pass

    # 5 bis) Journal d'intégration : chaque vente en ligne est arrivée du site, signée, puis appliquée
    for sale in sales_made:
        if sale.external_ref:
            payload = {
                "external_ref": sale.external_ref, "province": sale.province, "customer_name": sale.customer_name,
                "lines": [{"external_variant_id": ext_ids[it.variant_id][0], "label": ext_ids[it.variant_id][1],
                           "quantity": it.quantity, "unit_price": str(it.unit_price)} for it in sale.items],
            }
            session.add(IntegrationEvent(source="kamershoes", external_ref=sale.external_ref, status="applied",
                                         payload=payload, sale_id=sale.id, attempts=1,
                                         message=f"Vente {sale.number} enregistrée",
                                         created_at=sale.created_at, updated_at=sale.created_at))
    # … et une commande avec un nouveau coloris pas encore associé : à corriger dans l'écran Kamershoes
    atk += 1
    session.add(IntegrationEvent(
        source="kamershoes", external_ref=f"ATK-{atk:04d}", status="needs_mapping", attempts=1,
        payload={"external_ref": f"ATK-{atk:04d}", "province": "ON", "customer_name": "Chloé Lavoie",
                 "lines": [{"external_variant_id": "399", "label": "Sac Kribi · Cognac", "quantity": 1,
                            "unit_price": "219.99"}]},
        message="Article(s) à associer : Sac Kribi · Cognac (#399)",
        created_at=now - timedelta(hours=2), updated_at=now - timedelta(hours=2)))
    await session.flush()

    # 6) Une annulation et un inventaire, pour que le journal montre tous les types
    if len(sales_made) > 5:
        cancelled = sales_made[-6]
        cancelled.status = SaleStatus.CANCELLED
        for it in cancelled.items:
            v = await session.get(ProductVariant, it.variant_id)
            await apply_movement(session, variant=v, warehouse=whs["WPG"], type=MovementType.RETURN_IN,
                                 quantity=it.quantity, reference=cancelled.number, user_id=admin.id,
                                 note="Annulation : le client a changé de pointure")
    v = variants["DEIDO"][0]
    await apply_movement(session, variant=v, warehouse=whs["DLA"], type=MovementType.ADJUSTMENT, quantity=-1,
                         reference="INVENTAIRE", user_id=storekeeper.id, note="Inventaire mensuel : une paire abîmée")
    await _at(session, "INVENTAIRE", day(3, 1))

    await session.commit()
    return {"products": len(PRODUCTS), "sales": len(sales_made)}


async def main():
    async with SessionLocal() as session:
        result = await build_demo(session)
    print(f"Démo prête : {result['products']} produits, {result['sales']} ventes. "
          f"Connexion : {DEMO_USERS[0]['email']} / {DEMO_PASSWORD}")


if __name__ == "__main__":
    asyncio.run(main())
