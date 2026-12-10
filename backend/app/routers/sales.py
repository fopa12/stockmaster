import uuid
from datetime import datetime
from zoneinfo import ZoneInfo
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import settings
from app.database import get_session
from app.deps import get_current_user, require_roles
from app.invoice import build_invoice_pdf
from app.models import (
    MovementType, Product, ProductVariant, Role, Sale, SaleChannel, SaleItem, SaleStatus, StockMovement, User,
    Warehouse,
)
from app.schemas_sales import (
    CancelIn, ProfitReport, SaleIn, SaleItemOut, SaleOut, SaleSummary, TopProduct,
)
from app.services.stock import apply_movement, get_variant, get_warehouse
from app.taxes import compute_taxes, money

router = APIRouter(tags=["Ventes et rapports"], dependencies=[Depends(get_current_user)])

can_sell = require_roles(Role.SELLER, Role.MANAGER)
can_manage = require_roles(Role.MANAGER)


# ---------- Outils ----------

async def _load_sale(session: AsyncSession, sale_id: int) -> Sale:
    sale = await session.scalar(
        select(Sale).where(Sale.id == sale_id)
        .options(selectinload(Sale.items).selectinload(SaleItem.variant).selectinload(ProductVariant.product))
        .execution_options(populate_existing=True)
    )
    if not sale:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Vente introuvable")
    return sale


async def _to_out(session: AsyncSession, sale: Sale) -> SaleOut:
    items, cost_total = [], Decimal("0")
    for it in sale.items:
        line_total = money(it.unit_price * it.quantity)
        line_cost = money(it.unit_cost * it.quantity)
        cost_total += line_cost
        items.append(SaleItemOut(
            sku=it.variant.sku, product_name=it.variant.product.name, size_eu=it.variant.size_eu,
            quantity=it.quantity, unit_price=it.unit_price, unit_cost=it.unit_cost,
            line_total=line_total, line_profit=line_total - line_cost,
        ))
    profit = sale.subtotal - cost_total
    seller = await session.get(User, sale.created_by) if sale.created_by else None
    return SaleOut(
        id=sale.id, number=sale.number, channel=sale.channel, status=sale.status,
        external_ref=sale.external_ref, customer_name=sale.customer_name,
        customer_email=sale.customer_email, province=sale.province,
        subtotal=sale.subtotal, gst=sale.gst, pst=sale.pst, hst=sale.hst, total=sale.total,
        cost_total=cost_total, gross_profit=profit,
        margin_percent=round(float(profit / sale.subtotal * 100), 1) if sale.subtotal else 0.0,
        seller_name=seller.full_name if seller else None, created_at=sale.created_at, items=items,
    )


# ---------- Ventes ----------

@router.post("/sales", response_model=SaleOut, status_code=status.HTTP_201_CREATED)
async def create_sale(data: SaleIn, user: User = Depends(can_sell), session: AsyncSession = Depends(get_session)):
    if data.external_ref and await session.scalar(select(Sale.id).where(Sale.external_ref == data.external_ref)):
        raise HTTPException(status.HTTP_409_CONFLICT, f"La commande {data.external_ref} est déjà enregistrée")

    wh = await get_warehouse(session, data.warehouse_code)

    # 1) On vérifie et on sort le stock AVANT de créer la vente :
    #    une vente refusée (stock insuffisant…) ne consomme pas de numéro -> numérotation sans trou.
    token = f"TMP-{uuid.uuid4().hex[:12]}"
    items, subtotal = [], Decimal("0")
    for line in sorted(data.lines, key=lambda l: l.sku.upper()):
        variant = await get_variant(session, line.sku)
        product = await session.get(Product, variant.product_id)
        if not product.is_active:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"{product.name} n'est plus en vente")

        price = product.sale_price
        if line.unit_price is not None and line.unit_price != product.sale_price:
            if user.role not in (Role.ADMIN, Role.MANAGER):
                raise HTTPException(status.HTTP_403_FORBIDDEN, "Seul un gérant peut modifier le prix de vente")
            price = line.unit_price

        await apply_movement(
            session, variant=variant, warehouse=wh, type=MovementType.SALE_OUT,
            quantity=-line.quantity, reference=token, user_id=user.id,
        )
        items.append(SaleItem(
            variant_id=variant.id, warehouse_id=wh.id, quantity=line.quantity,
            unit_price=price, unit_cost=product.cost_price,  # coût figé au jour de la vente
        ))
        subtotal += money(price * line.quantity)

    # 2) Tout est bon : on crée la vente et on lui donne son numéro définitif
    taxes = compute_taxes(subtotal, data.province)
    sale = Sale(
        number=token, channel=data.channel, external_ref=data.external_ref,
        province=data.province, customer_name=data.customer_name, customer_email=data.customer_email,
        subtotal=subtotal, gst=taxes["gst"], pst=taxes["pst"], hst=taxes["hst"], total=taxes["total"],
        created_by=user.id, items=items,
    )
    session.add(sale)
    await session.flush()  # obtient l'id
    sale.number = f"SM-{datetime.now(ZoneInfo(settings.business_timezone)):%Y}-{sale.id:05d}"
    await session.execute(
        update(StockMovement).where(StockMovement.reference == token).values(reference=sale.number)
    )
    await session.commit()
    return await _to_out(session, await _load_sale(session, sale.id))


@router.get("/sales", response_model=list[SaleSummary])
async def list_sales(
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    channel: SaleChannel | None = None,
    status_: SaleStatus | None = Query(None, alias="status"),
    q: str | None = Query(None, description="Numéro, référence ou nom du client"),
    limit: int = Query(100, ge=1, le=500),
    session: AsyncSession = Depends(get_session),
):
    cost = (select(func.coalesce(func.sum(SaleItem.unit_cost * SaleItem.quantity), 0))
            .where(SaleItem.sale_id == Sale.id).scalar_subquery())
    query = select(Sale, cost)
    if date_from:
        query = query.where(Sale.created_at >= date_from)
    if date_to:
        query = query.where(Sale.created_at <= date_to)
    if channel:
        query = query.where(Sale.channel == channel)
    if status_:
        query = query.where(Sale.status == status_)
    if q:
        like = f"%{q}%"
        query = query.where(Sale.number.ilike(like) | Sale.external_ref.ilike(like) | Sale.customer_name.ilike(like))
    rows = await session.execute(query.order_by(Sale.created_at.desc(), Sale.id.desc()).limit(limit))
    return [
        SaleSummary(id=s.id, number=s.number, channel=s.channel, status=s.status,
                    customer_name=s.customer_name, province=s.province, total=s.total,
                    gross_profit=s.subtotal - money(c), created_at=s.created_at)
        for s, c in rows
    ]


@router.get("/sales/{sale_id}", response_model=SaleOut)
async def get_sale(sale_id: int, session: AsyncSession = Depends(get_session)):
    return await _to_out(session, await _load_sale(session, sale_id))


@router.post("/sales/{sale_id}/cancel", response_model=SaleOut)
async def cancel_sale(
    sale_id: int, data: CancelIn,
    user: User = Depends(can_manage), session: AsyncSession = Depends(get_session),
):
    """Annule la vente et remet les articles en stock dans leur entrepôt d'origine."""
    sale = await session.scalar(select(Sale).where(Sale.id == sale_id).with_for_update())
    if not sale:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Vente introuvable")
    if sale.status != SaleStatus.CONFIRMED:
        raise HTTPException(status.HTTP_409_CONFLICT, f"Cette vente est déjà {sale.status.value}")

    items = (await session.scalars(select(SaleItem).where(SaleItem.sale_id == sale.id)
                                   .options(selectinload(SaleItem.variant)))).all()
    for it in sorted(items, key=lambda i: i.variant.sku):
        await apply_movement(
            session, variant=it.variant, warehouse=await session.get(Warehouse, it.warehouse_id),
            type=MovementType.RETURN_IN, quantity=it.quantity,
            reference=sale.number, note=f"Annulation : {data.reason}", user_id=user.id,
        )
    sale.status = SaleStatus.CANCELLED
    await session.commit()
    return await _to_out(session, await _load_sale(session, sale_id))


@router.get("/sales/{sale_id}/invoice.pdf", response_class=Response)
async def invoice_pdf(
    sale_id: int,
    lang: str = Query("fr", pattern="^(fr|en)$"),
    session: AsyncSession = Depends(get_session),
):
    sale = await _to_out(session, await _load_sale(session, sale_id))
    pdf = build_invoice_pdf(sale, lang)
    return Response(pdf, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{sale.number}.pdf"'})


# ---------- Rapport des bénéfices ----------

@router.get("/reports/profit", response_model=ProfitReport)
async def profit_report(
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    _: User = Depends(can_manage),
    session: AsyncSession = Depends(get_session),
):
    """Ventes confirmées seulement. Les taxes sont à part : elles appartiennent à l'État."""
    def period(q):
        q = q.where(Sale.status == SaleStatus.CONFIRMED)
        if date_from:
            q = q.where(Sale.created_at >= date_from)
        if date_to:
            q = q.where(Sale.created_at <= date_to)
        return q

    count, revenue, taxes = (await session.execute(period(select(
        func.count(Sale.id), func.coalesce(func.sum(Sale.subtotal), 0),
        func.coalesce(func.sum(Sale.gst + Sale.pst + Sale.hst), 0),
    )))).one()

    cost = await session.scalar(period(
        select(func.coalesce(func.sum(SaleItem.unit_cost * SaleItem.quantity), 0))
        .join(Sale, Sale.id == SaleItem.sale_id)))

    by_channel = {
        ch.value: total for ch, total in await session.execute(period(
            select(Sale.channel, func.sum(Sale.subtotal)).group_by(Sale.channel)))
    }

    line_rev = SaleItem.unit_price * SaleItem.quantity
    line_cost = SaleItem.unit_cost * SaleItem.quantity
    top = await session.execute(period(
        select(Product.name, func.sum(SaleItem.quantity), func.sum(line_rev), func.sum(line_rev - line_cost))
        .join(Sale, Sale.id == SaleItem.sale_id)
        .join(ProductVariant, ProductVariant.id == SaleItem.variant_id)
        .join(Product, Product.id == ProductVariant.product_id)
        .group_by(Product.name).order_by(func.sum(line_rev - line_cost).desc()).limit(10)))

    revenue, cost = money(Decimal(revenue)), money(Decimal(cost))
    profit = revenue - cost
    return ProfitReport(
        date_from=date_from, date_to=date_to, sales_count=count,
        revenue=revenue, cost=cost, gross_profit=profit,
        margin_percent=round(float(profit / revenue * 100), 1) if revenue else 0.0,
        taxes_collected=money(Decimal(taxes)), by_channel=by_channel,
        top_products=[TopProduct(product_name=n, quantity=q, revenue=money(r), profit=money(p)) for n, q, r, p in top],
    )
