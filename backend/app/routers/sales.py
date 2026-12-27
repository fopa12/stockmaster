from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_session
from app.deps import get_current_user, require_roles, sees_finance
from app.invoice import build_invoice_pdf
from app.models import (
    MovementType, Product, ProductVariant, Role, Sale, SaleChannel, SaleItem, SaleStatus, User, Warehouse,
)
from app.schemas_sales import (
    CancelIn, ProfitReport, SaleIn, SaleItemOut, SaleOut, SaleSummary, TopProduct,
)
from app.services.clientflow_push import push_sale
from app.services.sales import record_sale
from app.services.stock import apply_movement
from app.services.stock_push import push_touched
from app.taxes import money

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


async def _to_out(session: AsyncSession, sale: Sale, finance: bool = True) -> SaleOut:
    items, cost_total = [], Decimal("0")
    for it in sale.items:
        line_total = money(it.unit_price * it.quantity)
        line_cost = money(it.unit_cost * it.quantity)
        cost_total += line_cost
        items.append(SaleItemOut(
            sku=it.variant.sku, product_name=it.variant.product.name, size_eu=it.variant.size_eu,
            quantity=it.quantity, unit_price=it.unit_price, unit_cost=it.unit_cost if finance else None,
            line_total=line_total, line_profit=line_total - line_cost if finance else None,
        ))
    profit = sale.subtotal - cost_total
    seller = await session.get(User, sale.created_by) if sale.created_by else None
    return SaleOut(
        id=sale.id, number=sale.number, channel=sale.channel, status=sale.status,
        external_ref=sale.external_ref, customer_name=sale.customer_name,
        customer_email=sale.customer_email, province=sale.province,
        subtotal=sale.subtotal, gst=sale.gst, pst=sale.pst, hst=sale.hst, total=sale.total,
        cost_total=cost_total if finance else None, gross_profit=profit if finance else None,
        margin_percent=(round(float(profit / sale.subtotal * 100), 1) if sale.subtotal else 0.0) if finance else None,
        seller_name=seller.full_name if seller else None, created_at=sale.created_at, items=items,
    )


# ---------- Ventes ----------

@router.post("/sales", response_model=SaleOut, status_code=status.HTTP_201_CREATED)
async def create_sale(data: SaleIn, user: User = Depends(can_sell), session: AsyncSession = Depends(get_session)):
    sale = await record_sale(session, data, user)
    await session.commit()
    await push_touched(session)
    sale = await _load_sale(session, sale.id)
    await push_sale(sale)
    return await _to_out(session, sale, sees_finance(user))


@router.get("/sales", response_model=list[SaleSummary])
async def list_sales(
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    channel: SaleChannel | None = None,
    status_: SaleStatus | None = Query(None, alias="status"),
    q: str | None = Query(None, description="Numéro, référence ou nom du client"),
    limit: int = Query(100, ge=1, le=500),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    finance = sees_finance(user)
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
                    gross_profit=s.subtotal - money(c) if finance else None, created_at=s.created_at)
        for s, c in rows
    ]


@router.get("/sales/{sale_id}", response_model=SaleOut)
async def get_sale(sale_id: int, user: User = Depends(get_current_user),
                   session: AsyncSession = Depends(get_session)):
    return await _to_out(session, await _load_sale(session, sale_id), sees_finance(user))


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
    await push_touched(session)
    sale = await _load_sale(session, sale_id)
    await push_sale(sale)
    return await _to_out(session, sale)


@router.post("/sales/{sale_id}/sync-clientflow")
async def resend_to_clientflow(sale_id: int, _: User = Depends(can_manage), session: AsyncSession = Depends(get_session)):
    """Renvoie une vente directe au CRM (si l'envoi automatique a échoué). Sans risque de doublon."""
    ok, detail = await push_sale(await _load_sale(session, sale_id))
    if not ok:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"ClientFlow : {detail}")
    return {"detail": detail}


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
