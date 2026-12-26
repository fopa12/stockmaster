from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.deps import get_current_user, require_roles
from app.models import (
    MovementType, Product, ProductVariant, Role, StockLevel, StockMovement, User, Warehouse,
)
from app.schemas_stock import (
    AdjustIn, AlertOut, LevelOut, MovementOut, OperationOut, ReceiveIn, TransferIn,
)
from app.services.stock import apply_movement, get_variant, get_warehouse, lock_level
from app.services.stock_push import push_touched

router = APIRouter(prefix="/stock", tags=["Stock"], dependencies=[Depends(get_current_user)])

# Les mouvements physiques : admin, gérant et magasinier
can_move = require_roles(Role.MANAGER, Role.STOREKEEPER)


def _level_out(level: StockLevel, sku: str, wh_code: str) -> LevelOut:
    return LevelOut(sku=sku, warehouse_code=wh_code, quantity=level.quantity,
                    reserved=level.reserved, available=level.quantity - level.reserved)


def _sorted_lines(lines):
    """Toujours verrouiller dans le même ordre (par SKU) pour éviter les blocages croisés."""
    return sorted(lines, key=lambda l: l.sku.upper())


@router.post("/receive", response_model=OperationOut)
async def receive(data: ReceiveIn, user: User = Depends(can_move), session: AsyncSession = Depends(get_session)):
    wh = await get_warehouse(session, data.warehouse_code)
    out = []
    for line in _sorted_lines(data.lines):
        v = await get_variant(session, line.sku)
        level = await apply_movement(
            session, variant=v, warehouse=wh, type=MovementType.PURCHASE_IN,
            quantity=line.quantity, unit_cost=line.unit_cost,
            reference=data.reference, note=data.note, user_id=user.id,
        )
        out.append(_level_out(level, v.sku, wh.code))
    await session.commit()
    await push_touched(session)  # stock du site mis à jour si WPG a changé
    total = sum(l.quantity for l in data.lines)
    return OperationOut(message=f"{total} article(s) reçu(s) à {wh.code}", levels=out)


@router.post("/transfer", response_model=OperationOut)
async def transfer(data: TransferIn, user: User = Depends(can_move), session: AsyncSession = Depends(get_session)):
    src = await get_warehouse(session, data.from_warehouse)
    dst = await get_warehouse(session, data.to_warehouse)
    ref = data.reference or f"TR-{datetime.now():%Y%m%d-%H%M%S}"
    out = []
    for line in _sorted_lines(data.lines):
        v = await get_variant(session, line.sku)
        lvl_src = await apply_movement(
            session, variant=v, warehouse=src, type=MovementType.TRANSFER_OUT,
            quantity=-line.quantity, reference=ref, note=data.note, user_id=user.id,
        )
        lvl_dst = await apply_movement(
            session, variant=v, warehouse=dst, type=MovementType.TRANSFER_IN,
            quantity=line.quantity, reference=ref, note=data.note, user_id=user.id,
        )
        out += [_level_out(lvl_src, v.sku, src.code), _level_out(lvl_dst, v.sku, dst.code)]
    await session.commit()
    await push_touched(session)  # stock du site mis à jour si WPG a changé
    total = sum(l.quantity for l in data.lines)
    return OperationOut(message=f"{total} article(s) transféré(s) de {src.code} vers {dst.code} ({ref})", levels=out)


@router.post("/adjust", response_model=OperationOut)
async def adjust(data: AdjustIn, user: User = Depends(can_move), session: AsyncSession = Depends(get_session)):
    wh = await get_warehouse(session, data.warehouse_code)
    v = await get_variant(session, data.sku)
    level = await lock_level(session, v.id, wh.id)
    if data.counted_quantity < level.reserved:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"{level.reserved} article(s) sont réservés par des commandes en cours : "
            f"la quantité comptée ne peut pas être inférieure",
        )
    delta = data.counted_quantity - level.quantity
    if delta == 0:
        return OperationOut(message="Aucun écart : stock déjà juste", levels=[_level_out(level, v.sku, wh.code)])
    level = await apply_movement(
        session, variant=v, warehouse=wh, type=MovementType.ADJUSTMENT,
        quantity=delta, reference="INVENTAIRE", note=data.reason, user_id=user.id,
    )
    await session.commit()
    await push_touched(session)  # stock du site mis à jour si WPG a changé
    sign = "+" if delta > 0 else ""
    return OperationOut(message=f"Écart de {sign}{delta} enregistré pour {v.sku} à {wh.code}",
                        levels=[_level_out(level, v.sku, wh.code)])


@router.get("/movements", response_model=list[MovementOut])
async def list_movements(
    sku: str | None = None,
    warehouse_code: str | None = None,
    type: MovementType | None = None,
    reference: str | None = None,
    limit: int = Query(100, ge=1, le=500),
    session: AsyncSession = Depends(get_session),
):
    """Journal des mouvements, du plus récent au plus ancien."""
    q = (
        select(StockMovement, ProductVariant.sku, Warehouse.code, User.full_name)
        .join(ProductVariant, ProductVariant.id == StockMovement.variant_id)
        .join(Warehouse, Warehouse.id == StockMovement.warehouse_id)
        .outerjoin(User, User.id == StockMovement.user_id)
    )
    if sku:
        q = q.where(ProductVariant.sku == sku.upper())
    if warehouse_code:
        q = q.where(Warehouse.code == warehouse_code.upper())
    if type:
        q = q.where(StockMovement.type == type)
    if reference:
        q = q.where(StockMovement.reference == reference)
    rows = await session.execute(q.order_by(StockMovement.created_at.desc(), StockMovement.id.desc()).limit(limit))
    return [
        MovementOut(id=m.id, created_at=m.created_at, type=m.type, sku=s, warehouse_code=c,
                    quantity=m.quantity, unit_cost=m.unit_cost, reference=m.reference, note=m.note,
                    user_name=u)
        for m, s, c, u in rows
    ]


@router.get("/alerts", response_model=list[AlertOut])
async def low_stock_alerts(
    warehouse_code: str | None = Query(None, description="Ex. WPG pour ne voir que Winnipeg"),
    session: AsyncSession = Depends(get_session),
):
    """Pointures dont le stock disponible est au seuil d'alerte ou en dessous (y compris jamais reçues)."""
    q = (
        select(ProductVariant, Product.name, Warehouse.code, StockLevel)
        .join(Product, Product.id == ProductVariant.product_id)
        .join(Warehouse, Warehouse.is_active.is_(True))
        .outerjoin(StockLevel, and_(StockLevel.variant_id == ProductVariant.id,
                                    StockLevel.warehouse_id == Warehouse.id))
        .where(ProductVariant.is_active.is_(True), Product.is_active.is_(True))
    )
    if warehouse_code:
        q = q.where(Warehouse.code == warehouse_code.upper())
    alerts = []
    for v, name, code, lvl in await session.execute(q.order_by(Warehouse.code, ProductVariant.sku)):
        available = (lvl.quantity - lvl.reserved) if lvl else 0
        if available <= v.reorder_level:
            alerts.append(AlertOut(sku=v.sku, product_name=name, size_eu=v.size_eu,
                                   warehouse_code=code, available=available, reorder_level=v.reorder_level))
    return alerts
