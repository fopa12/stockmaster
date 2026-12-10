"""
Données de départ : entrepôts et catégories.
Lancer une fois avec :  python -m app.seed
Peut être relancé sans créer de doublons.
"""
import asyncio

from sqlalchemy import select

from app.database import SessionLocal
from app.models import Category, Warehouse

WAREHOUSES = [
    {"code": "DLA", "name": "Atelier de Douala", "city": "Douala", "country": "CM"},
    {"code": "WPG", "name": "Entrepôt de Winnipeg", "city": "Winnipeg", "country": "CA"},
]

# Les mêmes catégories que la boutique Kamershoes Canada
CATEGORIES = [
    {"name": "Mocassins", "name_en": "Loafers", "size_system": "shoe"},
    {"name": "Babouches", "name_en": "Babouches", "size_system": "shoe"},
    {"name": "Sandales", "name_en": "Sandals", "size_system": "shoe"},
    {"name": "Sacs de luxe", "name_en": "Luxury bags", "size_system": "none"},
    {"name": "Ceintures", "name_en": "Belts", "size_system": "belt"},
    {"name": "Portefeuilles & porte-cartes", "name_en": "Wallets & card holders", "size_system": "none"},
]

# Anciennes catégories renommées (les produits déjà créés suivent automatiquement)
RENAMES = {"Chaussures": "Mocassins", "Sacs": "Sacs de luxe"}


async def main():
    async with SessionLocal() as session:
        for w in WAREHOUSES:
            exists = await session.scalar(select(Warehouse).where(Warehouse.code == w["code"]))
            if not exists:
                session.add(Warehouse(**w))
        for old, new in RENAMES.items():
            cat = await session.scalar(select(Category).where(Category.name == old))
            if cat and not await session.scalar(select(Category).where(Category.name == new)):
                cat.name = new
        await session.flush()
        for c in CATEGORIES:
            cat = await session.scalar(select(Category).where(Category.name == c["name"]))
            if cat:
                cat.name_en, cat.size_system = c["name_en"], c["size_system"]
            else:
                session.add(Category(**c))
        await session.commit()
    print(f"Données de départ OK : {len(WAREHOUSES)} entrepôts, {len(CATEGORIES)} catégories")


if __name__ == "__main__":
    asyncio.run(main())
