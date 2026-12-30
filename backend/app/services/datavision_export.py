"""
Export en LECTURE SEULE pour DataVision (analyse des données).

- DataVision demande, StockMaster répond : aucune donnée ne part toute seule.
- Aucun nom ni e-mail ne sort. Un client devient un code (customer_key), toujours le même pour la même personne.
- La clé qui fabrique ce code (CUSTOMER_KEY_SECRET) n'est jamais donnée à DataVision : même avec
  la liste des e-mails, on ne pourrait pas y retrouver un client.
- Sans DATAVISION_SECRET et CUSTOMER_KEY_SECRET, l'export est fermé. Il l'est toujours dans la démo.
"""
import hashlib
import hmac
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import settings
from app.models import Product, ProductVariant, Sale, SaleChannel, SaleItem, SaleStatus, StockLevel

PAGE = 500


def configured() -> bool:
    return bool(settings.datavision_secret and settings.customer_key_secret and not settings.demo_mode)


def customer_key(email: str | None) -> str | None:
    email = (email or "").strip().lower()
    return hmac.new(settings.customer_key_secret.encode(), email.encode(), hashlib.sha256).hexdigest() if email else None


def _money(value: Decimal) -> str:
    return str(value)  # en texte : aucun arrondi en route


async def export_products(session: AsyncSession, cursor: int) -> tuple[list[dict], int]:
    rows = (await session.scalars(
        select(ProductVariant).where(ProductVariant.id > cursor).order_by(ProductVariant.id).limit(PAGE)
        .options(selectinload(ProductVariant.product).selectinload(Product.category)))).all()
    return [{
        "sku": v.sku, "model_code": v.product.code, "name": v.product.name, "name_en": v.product.name_en,
        "category": v.product.category.name, "category_en": v.product.category.name_en, "size": v.size_eu,
        "cost_price": _money(v.product.cost_price), "sale_price": _money(v.product.sale_price),
        "reorder_level": v.reorder_level, "is_active": v.is_active and v.product.is_active,
    } for v in rows], rows[-1].id if rows else cursor


async def export_sales(session: AsyncSession, cursor: int) -> tuple[list[dict], int]:
    rows = (await session.scalars(
        select(Sale).where(Sale.id > cursor).order_by(Sale.id).limit(PAGE)
        .options(selectinload(Sale.items).selectinload(SaleItem.variant)))).all()
    return [{
        "sale_ref": s.number, "order_ref": s.external_ref, "sold_at": s.created_at.isoformat(),
        "channel": "store" if s.channel == SaleChannel.STORE else "online",
        "status": "confirmed" if s.status == SaleStatus.CONFIRMED else "cancelled",
        "province": s.province, "customer_key": customer_key(s.customer_email),
        "lines": [{"line_no": n, "sku": i.variant.sku, "quantity": i.quantity,
                   "unit_price": _money(i.unit_price), "unit_cost": _money(i.unit_cost)}
                  for n, i in enumerate(sorted(s.items, key=lambda i: i.id), 1)],
    } for s in rows], rows[-1].id if rows else cursor


async def export_stock(session: AsyncSession, cursor: int) -> tuple[list[dict], int]:
    rows = (await session.scalars(
        select(StockLevel).where(StockLevel.id > cursor).order_by(StockLevel.id).limit(PAGE)
        .options(selectinload(StockLevel.variant), selectinload(StockLevel.warehouse)))).all()
    return [{"sku": r.variant.sku, "warehouse": r.warehouse.code, "quantity": r.quantity, "reserved": r.reserved}
            for r in rows], rows[-1].id if rows else cursor


EXPORTS = {"products": export_products, "sales": export_sales, "stock": export_stock}


async def export_page(session: AsyncSession, kind: str, cursor: int) -> dict:
    items, last = await EXPORTS[kind](session, cursor)
    return {"kind": kind, "items": items, "next_cursor": last if len(items) == PAGE else None,
            "exported_at": datetime.now(timezone.utc).isoformat()}
