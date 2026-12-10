"""Toutes les données du tableau de bord en une seule requête."""
from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_session
from app.deps import get_current_user
from app.models import (
    Product, ProductVariant, Role, Sale, SaleItem, SaleStatus, StockLevel, User, Warehouse,
)
from app.taxes import money

router = APIRouter(prefix="/dashboard", tags=["Tableau de bord"])


class WarehouseStock(BaseModel):
    code: str
    name: str
    units: int


class DayPoint(BaseModel):
    day: str
    revenue: Decimal


class RecentSale(BaseModel):
    id: int
    number: str
    customer_name: str | None
    channel: str
    total: Decimal
    created_at: datetime


class TopItem(BaseModel):
    name: str
    quantity: int


class LowStock(BaseModel):
    sku: str
    name: str
    warehouse_code: str
    available: int


class Dashboard(BaseModel):
    can_see_finance: bool
    stock_units: int
    stock_value_cost: Decimal | None      # masqué aux vendeurs et magasiniers
    stock_value_sale: Decimal
    month_revenue: Decimal
    month_profit: Decimal | None
    month_sales_count: int
    low_stock_count: int
    by_warehouse: list[WarehouseStock]
    revenue_30_days: list[DayPoint]
    recent_sales: list[RecentSale]
    top_products: list[TopItem]
    low_stock: list[LowStock]


@router.get("", response_model=Dashboard)
async def dashboard(user: User = Depends(get_current_user), session: AsyncSession = Depends(get_session)):
    finance = user.role in (Role.ADMIN, Role.MANAGER)
    tz = ZoneInfo(settings.business_timezone)
    now = datetime.now(tz)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    since_30 = (now - timedelta(days=29)).replace(hour=0, minute=0, second=0, microsecond=0)
    confirmed = Sale.status == SaleStatus.CONFIRMED

    # Valeur du stock
    units, cost_value, sale_value = (await session.execute(
        select(func.coalesce(func.sum(StockLevel.quantity), 0),
               func.coalesce(func.sum(StockLevel.quantity * Product.cost_price), 0),
               func.coalesce(func.sum(StockLevel.quantity * Product.sale_price), 0))
        .join(ProductVariant, ProductVariant.id == StockLevel.variant_id)
        .join(Product, Product.id == ProductVariant.product_id)
    )).one()

    by_wh = [WarehouseStock(code=c, name=n, units=u) for c, n, u in await session.execute(
        select(Warehouse.code, Warehouse.name, func.coalesce(func.sum(StockLevel.quantity), 0))
        .outerjoin(StockLevel, StockLevel.warehouse_id == Warehouse.id)
        .where(Warehouse.is_active.is_(True)).group_by(Warehouse.id).order_by(Warehouse.code))]

    # Ventes du mois
    m_count, m_revenue = (await session.execute(
        select(func.count(Sale.id), func.coalesce(func.sum(Sale.subtotal), 0))
        .where(confirmed, Sale.created_at >= month_start))).one()
    m_cost = await session.scalar(
        select(func.coalesce(func.sum(SaleItem.unit_cost * SaleItem.quantity), 0))
        .join(Sale, Sale.id == SaleItem.sale_id).where(confirmed, Sale.created_at >= month_start))

    # Chiffre d'affaires par jour (30 jours, jours sans vente = 0)
    # Jour calculé dans le fuseau de l'entreprise, pas celui du serveur
    day = func.date(func.timezone(settings.business_timezone, Sale.created_at))
    per_day = {d: v for d, v in await session.execute(
        select(day, func.sum(Sale.subtotal)).where(confirmed, Sale.created_at >= since_30).group_by(day))}
    series = []
    for i in range(30):
        d = (since_30 + timedelta(days=i)).date()
        series.append(DayPoint(day=d.isoformat(), revenue=money(Decimal(per_day.get(d, 0)))))

    recent = [RecentSale(id=s.id, number=s.number, customer_name=s.customer_name, channel=s.channel.value,
                         total=s.total, created_at=s.created_at)
              for s in await session.scalars(select(Sale).where(confirmed).order_by(Sale.created_at.desc()).limit(6))]

    top = [TopItem(name=n, quantity=q) for n, q in await session.execute(
        select(Product.name, func.sum(SaleItem.quantity))
        .join(Sale, Sale.id == SaleItem.sale_id)
        .join(ProductVariant, ProductVariant.id == SaleItem.variant_id)
        .join(Product, Product.id == ProductVariant.product_id)
        .where(confirmed, Sale.created_at >= since_30)
        .group_by(Product.name).order_by(func.sum(SaleItem.quantity).desc()).limit(5))]

    # Ruptures et stocks bas (pointures actives, tous entrepôts)
    low = []
    for v, name, code, lvl in await session.execute(
        select(ProductVariant, Product.name, Warehouse.code, StockLevel)
        .join(Product, Product.id == ProductVariant.product_id)
        .join(Warehouse, Warehouse.is_active.is_(True))
        .outerjoin(StockLevel, and_(StockLevel.variant_id == ProductVariant.id, StockLevel.warehouse_id == Warehouse.id))
        .where(ProductVariant.is_active.is_(True), Product.is_active.is_(True))
        .order_by(Warehouse.code, ProductVariant.sku)
    ):
        available = (lvl.quantity - lvl.reserved) if lvl else 0
        if available <= v.reorder_level:
            low.append(LowStock(sku=v.sku, name=name, warehouse_code=code, available=available))

    m_revenue = money(Decimal(m_revenue))
    return Dashboard(
        can_see_finance=finance,
        stock_units=units,
        stock_value_cost=money(Decimal(cost_value)) if finance else None,
        stock_value_sale=money(Decimal(sale_value)),
        month_revenue=m_revenue,
        month_profit=(m_revenue - money(Decimal(m_cost))) if finance else None,
        month_sales_count=m_count,
        low_stock_count=len(low),
        by_warehouse=by_wh,
        revenue_30_days=series,
        recent_sales=recent,
        top_products=top,
        low_stock=sorted(low, key=lambda x: x.available)[:8],
    )
