"""Intégration Kamershoes : réception des commandes du site, journal, correspondances et simulation (démo)."""
import json
import random
import time

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import settings
from app.database import get_session
from app.deps import require_roles
from app.models import (
    IntegrationEvent, IntegrationMapping, Product, ProductVariant, Role, Sale, StockLevel, User, Warehouse,
)
from app.services.integration import (
    SOURCE, apply_event, receive_order, sign, verify_signature,
)
from app.services import stock_push

router = APIRouter(prefix="/integrations/kamershoes", tags=["Intégration Kamershoes"])
can_manage = require_roles(Role.MANAGER)


# ---------- Schémas ----------

class EventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    external_ref: str
    status: str
    message: str | None
    sale_id: int | None
    sale_number: str | None = None
    attempts: int
    created_at: object
    updated_at: object
    payload: dict


class MappingIn(BaseModel):
    external_variant_id: str = Field(min_length=1, max_length=64)
    label: str = Field(min_length=1, max_length=200)
    sku: str = Field(min_length=1, max_length=50)


class MappingOut(BaseModel):
    id: int
    external_variant_id: str
    label: str
    sku: str
    product_name: str


# ---------- Réception (appelée par le site Kamershoes) ----------

@router.post("/orders")
async def receive(
    request: Request,
    x_stockmaster_timestamp: str | None = Header(None),
    x_stockmaster_signature: str | None = Header(None),
    session: AsyncSession = Depends(get_session),
):
    """
    Commande payée envoyée par le site. En-têtes : X-StockMaster-Timestamp (secondes Unix) et
    X-StockMaster-Signature = « sha256= » + HMAC-SHA256(secret, timestamp + "." + corps).
    """
    body = await request.body()
    verify_signature(body, x_stockmaster_timestamp, x_stockmaster_signature)
    try:
        payload = json.loads(body)
    except ValueError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "JSON invalide")
    if not isinstance(payload, dict):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "JSON invalide")
    event = await receive_order(session, payload)
    await stock_push.push_touched(session)  # le site reçoit le nouveau stock de Winnipeg
    return {"status": event.status, "message": event.message, "sale_id": event.sale_id}


# ---------- Écran « Kamershoes » ----------

@router.get("/status")
async def integration_status(_: User = Depends(can_manage), session: AsyncSession = Depends(get_session)):
    counts = dict((await session.execute(
        select(IntegrationEvent.status, func.count()).where(IntegrationEvent.source == SOURCE)
        .group_by(IntegrationEvent.status))).all())
    last = await session.scalar(select(func.max(IntegrationEvent.created_at)).where(IntegrationEvent.source == SOURCE))
    return {
        "configured": bool(settings.kamershoes_webhook_secret),
        "demo": settings.demo_mode,
        "endpoint": "/api/integrations/kamershoes/orders",
        "warehouse": settings.integration_warehouse,
        "counts": {k: counts.get(k, 0) for k in ("applied", "needs_mapping", "failed")},
        "stock_sync": stock_push.configured(),
        "last_event_at": last,
    }


@router.get("/events", response_model=list[EventOut])
async def list_events(
    status_: str | None = None, limit: int = 100,
    _: User = Depends(can_manage), session: AsyncSession = Depends(get_session),
):
    q = (select(IntegrationEvent, Sale.number).outerjoin(Sale, Sale.id == IntegrationEvent.sale_id)
         .where(IntegrationEvent.source == SOURCE))
    if status_:
        q = q.where(IntegrationEvent.status == status_)
    rows = await session.execute(q.order_by(IntegrationEvent.created_at.desc(), IntegrationEvent.id.desc()).limit(min(limit, 500)))
    out = []
    for ev, number in rows:
        item = EventOut.model_validate(ev)
        item.sale_number = number
        out.append(item)
    return out


@router.post("/events/{event_id}/retry", response_model=EventOut)
async def retry_event(event_id: int, _: User = Depends(can_manage), session: AsyncSession = Depends(get_session)):
    """Relance une commande en attente (après une association ou une réception de stock)."""
    ev = await session.scalar(select(IntegrationEvent).where(IntegrationEvent.id == event_id).with_for_update())
    if not ev:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Commande introuvable")
    if ev.status != "applied":
        ev.attempts += 1
        await apply_event(session, ev)
        await session.commit()
        await session.refresh(ev)  # updated_at est recalculé par la base
        await stock_push.push_touched(session)
    number = await session.scalar(select(Sale.number).where(Sale.id == ev.sale_id)) if ev.sale_id else None
    item = EventOut.model_validate(ev)
    item.sale_number = number
    return item


@router.get("/mappings", response_model=list[MappingOut])
async def list_mappings(_: User = Depends(can_manage), session: AsyncSession = Depends(get_session)):
    rows = (await session.scalars(
        select(IntegrationMapping).where(IntegrationMapping.source == SOURCE)
        .options(selectinload(IntegrationMapping.variant).selectinload(ProductVariant.product))
        .order_by(IntegrationMapping.label))).all()
    return [MappingOut(id=m.id, external_variant_id=m.external_variant_id, label=m.label,
                       sku=m.variant.sku, product_name=m.variant.product.name) for m in rows]


@router.post("/mappings", response_model=MappingOut, status_code=status.HTTP_201_CREATED)
async def save_mapping(data: MappingIn, _: User = Depends(can_manage), session: AsyncSession = Depends(get_session)):
    """Associe un article du site à un SKU (ou corrige une association existante)."""
    variant = await session.scalar(select(ProductVariant).where(ProductVariant.sku == data.sku.upper())
                                   .options(selectinload(ProductVariant.product)))
    if not variant:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"SKU inconnu : {data.sku}")
    m = await session.scalar(select(IntegrationMapping).where(
        IntegrationMapping.source == SOURCE, IntegrationMapping.external_variant_id == data.external_variant_id))
    if m:
        m.variant_id, m.label = variant.id, data.label
    else:
        m = IntegrationMapping(source=SOURCE, external_variant_id=data.external_variant_id,
                               label=data.label, variant_id=variant.id)
        session.add(m)
    await session.commit()
    await stock_push.push(session, {variant.id})  # le site prend tout de suite le stock de WPG de cet article
    return MappingOut(id=m.id, external_variant_id=m.external_variant_id, label=m.label,
                      sku=variant.sku, product_name=variant.product.name)


@router.delete("/mappings/{mapping_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_mapping(mapping_id: int, _: User = Depends(can_manage), session: AsyncSession = Depends(get_session)):
    m = await session.get(IntegrationMapping, mapping_id)
    if not m:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Association introuvable")
    await session.delete(m)
    await session.commit()


# ---------- Stock du site ----------

@router.post("/stock-sync")
async def sync_site_stock(_: User = Depends(can_manage), session: AsyncSession = Depends(get_session)):
    """Renvoie au site le stock disponible à Winnipeg de TOUS les articles associés (rattrapage après une panne)."""
    if not stock_push.configured():
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Synchronisation non configurée : ajoute KAMERSHOES_API_URL et le secret partagé")
    result = await stock_push.push(session)
    if not result["ok"]:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Le site n'a pas répondu : {result['detail']}")
    return result


# ---------- Démo : une vraie commande signée, envoyée comme le ferait le site ----------

CUSTOMERS = ["Julie Tremblay", "Kevin Roy", "Aminata Diallo", "Olivier Bouchard", "Priya Patel", "Grace Mbarga"]


@router.post("/simulate")
async def simulate_order(_: User = Depends(can_manage), session: AsyncSession = Depends(get_session)):
    """Démo seulement : fabrique une commande du site, la signe, et la fait passer par la vraie porte d'entrée."""
    if not settings.demo_mode:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not Found")

    # Articles associés ET disponibles à Winnipeg
    rows = (await session.execute(
        select(IntegrationMapping, Product.sale_price)
        .join(ProductVariant, ProductVariant.id == IntegrationMapping.variant_id)
        .join(Product, Product.id == ProductVariant.product_id)
        .join(StockLevel, StockLevel.variant_id == ProductVariant.id)
        .join(Warehouse, Warehouse.id == StockLevel.warehouse_id)
        .where(Warehouse.code == settings.integration_warehouse,
               StockLevel.quantity - StockLevel.reserved > 0, Product.is_active.is_(True)))).all()
    if not rows:
        raise HTTPException(status.HTTP_409_CONFLICT, "Plus aucun article disponible à Winnipeg pour la démo")

    refs = (await session.scalars(select(IntegrationEvent.external_ref).where(IntegrationEvent.source == SOURCE))).all()
    refs += (await session.scalars(select(Sale.external_ref).where(Sale.external_ref.is_not(None)))).all()
    next_n = max([int(r.split("-")[1]) for r in refs if r and r.startswith("ATK-")] or [1000]) + 1

    picks = random.sample(rows, k=min(len(rows), random.choice([1, 1, 2])))
    payload = {
        "external_ref": f"ATK-{next_n:04d}",
        "province": random.choice(["MB", "ON", "QC", "AB", "BC"]),
        "customer_name": random.choice(CUSTOMERS),
        "lines": [{"external_variant_id": m.external_variant_id, "label": m.label,
                   "quantity": 1, "unit_price": str(price)} for m, price in picks],
    }
    # Exactement le même chemin qu'une vraie commande : corps signé, signature vérifiée, puis traitement
    body = json.dumps(payload).encode()
    ts = str(int(time.time()))
    secret = settings.kamershoes_webhook_secret or "secret-de-demonstration"
    verify_signature(body, ts, sign(secret, ts, body), secret=secret)
    event = await receive_order(session, json.loads(body))
    await stock_push.push_touched(session)
    return {"external_ref": event.external_ref, "status": event.status, "message": event.message, "sale_id": event.sale_id}
