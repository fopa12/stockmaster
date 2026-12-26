"""
Moteur de stock : la SEULE porte d'entrée pour modifier une quantité.
Chaque changement :
  1. verrouille la ligne de stock (SELECT ... FOR UPDATE) -> pas de conflit si deux personnes agissent en même temps
  2. vérifie la règle métier (pas de stock négatif, pas toucher au stock réservé)
  3. écrit le mouvement dans le journal
Tout se fait dans la transaction de l'appelant : si une ligne échoue, rien n'est enregistré.
"""
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import MovementType, ProductVariant, StockLevel, StockMovement, Warehouse


async def get_warehouse(session: AsyncSession, code: str) -> Warehouse:
    wh = await session.scalar(select(Warehouse).where(Warehouse.code == code.upper(), Warehouse.is_active.is_(True)))
    if not wh:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Entrepôt inconnu : {code}")
    return wh


async def get_variant(session: AsyncSession, sku: str) -> ProductVariant:
    v = await session.scalar(select(ProductVariant).where(ProductVariant.sku == sku.upper()))
    if not v:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"SKU inconnu : {sku}")
    if not v.is_active:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"SKU désactivé : {sku}")
    return v


async def lock_level(session: AsyncSession, variant_id: int, warehouse_id: int) -> StockLevel:
    """Récupère (ou crée à 0) la ligne de stock et la verrouille jusqu'à la fin de la transaction."""
    await session.execute(
        insert(StockLevel)
        .values(variant_id=variant_id, warehouse_id=warehouse_id, quantity=0, reserved=0)
        .on_conflict_do_nothing(index_elements=["variant_id", "warehouse_id"])
    )
    return await session.scalar(
        select(StockLevel)
        .where(StockLevel.variant_id == variant_id, StockLevel.warehouse_id == warehouse_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


async def apply_movement(
    session: AsyncSession,
    *,
    variant: ProductVariant,
    warehouse: Warehouse,
    type: MovementType,
    quantity: int,               # + entrée, - sortie
    reference: str | None = None,
    note: str | None = None,
    unit_cost: Decimal | None = None,
    user_id: int | None = None,
) -> StockLevel:
    if quantity == 0:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "La quantité ne peut pas être 0")

    level = await lock_level(session, variant.id, warehouse.id)
    available = level.quantity - level.reserved

    if quantity < 0 and -quantity > available:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Stock insuffisant pour {variant.sku} à {warehouse.code} : "
            f"{available} disponible(s), {-quantity} demandé(s)",
        )

    level.quantity += quantity
    # Noté pour la synchronisation du stock du site, envoyée après le commit (services/stock_push.py)
    session.info.setdefault("touched_stock", set()).add((variant.id, warehouse.id))
    session.add(StockMovement(
        variant_id=variant.id, warehouse_id=warehouse.id, type=type, quantity=quantity,
        reference=reference, note=note, unit_cost=unit_cost, user_id=user_id,
    ))
    return level
