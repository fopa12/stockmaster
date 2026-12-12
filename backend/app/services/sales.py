"""Enregistrement d'une vente : utilisé par l'API (caisse) et par la génération des données de démo."""
import uuid
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import MovementType, Product, Role, Sale, SaleItem, StockMovement, User
from app.schemas_sales import SaleIn
from app.services.stock import apply_movement, get_variant, get_warehouse
from app.taxes import compute_taxes, money


async def record_sale(session: AsyncSession, data: SaleIn, user: User, at: datetime | None = None) -> Sale:
    """
    Vérifie, sort le stock et crée la vente, sans valider la transaction (l'appelant fait commit).
    `at` permet de dater la vente dans le passé (données de démo uniquement).
    """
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
    if at is not None:
        sale.created_at = at
    session.add(sale)
    await session.flush()  # obtient l'id

    when = at or datetime.now(ZoneInfo(settings.business_timezone))
    sale.number = f"SM-{when:%Y}-{sale.id:05d}"
    values = {"reference": sale.number}
    if at is not None:
        values["created_at"] = at
    await session.execute(update(StockMovement).where(StockMovement.reference == token).values(**values))
    return sale
