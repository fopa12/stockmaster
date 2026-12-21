"""
Intégration Kamershoes -> StockMaster.

Le site Kamershoes envoie chaque commande PAYÉE (signée avec un secret partagé).
StockMaster :
  1. vérifie la signature et la fraîcheur du message (pas de faux message, pas de rejeu) ;
  2. garde une trace de la commande (IntegrationEvent), une seule fois par numéro ATK-… ;
  3. retrouve chaque article grâce à la table de correspondance (ou à son SKU) ;
  4. enregistre la vente « Kamershoes en ligne » et retire le stock de Winnipeg.
Si un article n'est pas encore associé, ou si le stock manque, la commande reste visible
dans l'écran « Kamershoes » pour être corrigée puis relancée : rien n'est perdu.
"""
import hashlib
import hmac
import time
from decimal import Decimal
from types import SimpleNamespace

from fastapi import HTTPException, status
from pydantic import BaseModel, EmailStr, Field, ValidationError
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import IntegrationEvent, IntegrationMapping, ProductVariant, Role, Sale, SaleChannel
from app.schemas_sales import SaleIn
from app.services.sales import record_sale
from app.taxes import PROVINCES

SOURCE = "kamershoes"
MAX_AGE_SECONDS = 300
# Les commandes du site ne sont pas saisies par un employé : un « utilisateur système »
# avec les droits du gérant (le prix payé sur le site peut différer du prix catalogue).
SYSTEM_USER = SimpleNamespace(id=None, role=Role.MANAGER)


# ---------- Format du message envoyé par le site ----------

class OrderLineIn(BaseModel):
    external_variant_id: str = Field(min_length=1, max_length=64)
    label: str = Field(max_length=200)
    quantity: int = Field(gt=0, le=1000)
    unit_price: Decimal = Field(gt=0, max_digits=10, decimal_places=2)
    sku: str | None = Field(None, max_length=50)  # facultatif : si le site connaît déjà le SKU


class KamershoesOrderIn(BaseModel):
    external_ref: str = Field(pattern=r"^ATK-\d+$", max_length=50)
    province: str | None = None
    customer_name: str | None = Field(None, max_length=150)
    customer_email: EmailStr | None = None
    lines: list[OrderLineIn] = Field(min_length=1, max_length=100)


# ---------- Signature ----------

def sign(secret: str, timestamp: str, body: bytes) -> str:
    digest = hmac.new(secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def verify_signature(body: bytes, timestamp: str | None, signature: str | None, secret: str | None = None) -> None:
    secret = secret or settings.kamershoes_webhook_secret
    if not secret:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Intégration Kamershoes non configurée")
    if not timestamp or not signature or not timestamp.isdigit():
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Signature manquante")
    if abs(time.time() - int(timestamp)) > MAX_AGE_SECONDS:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Message trop ancien ou horloge décalée")
    if not hmac.compare_digest(sign(secret, timestamp, body), signature):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Signature invalide")


# ---------- Traitement ----------

async def _resolve(session: AsyncSession, line: OrderLineIn) -> ProductVariant | None:
    if line.sku:
        v = await session.scalar(select(ProductVariant).where(ProductVariant.sku == line.sku.upper()))
        if v:
            return v
    mapping = await session.scalar(select(IntegrationMapping).where(
        IntegrationMapping.source == SOURCE, IntegrationMapping.external_variant_id == line.external_variant_id))
    return await session.get(ProductVariant, mapping.variant_id) if mapping else None


async def apply_event(session: AsyncSession, event: IntegrationEvent) -> IntegrationEvent:
    """Essaie d'enregistrer la vente. Ne lève pas d'erreur : le résultat est écrit dans l'événement."""
    if event.status == "applied":
        return event
    try:
        order = KamershoesOrderIn.model_validate(event.payload)
    except ValidationError as err:
        event.status, event.message = "failed", f"Commande illisible : {err.errors()[0]['msg']}"
        return event

    # Vente déjà saisie à la main avec ce numéro ? On la relie simplement.
    existing = await session.scalar(select(Sale).where(Sale.external_ref == order.external_ref))
    if existing:
        event.status, event.sale_id, event.message = "applied", existing.id, "Déjà enregistrée dans StockMaster"
        return event

    sale_lines, missing = [], []
    for line in order.lines:
        variant = await _resolve(session, line)
        if variant is None:
            missing.append(line)
        else:
            sale_lines.append({"sku": variant.sku, "quantity": line.quantity, "unit_price": line.unit_price})
    if missing:
        event.status = "needs_mapping"
        event.message = "Article(s) à associer : " + ", ".join(f"{l.label} (#{l.external_variant_id})" for l in missing)
        return event

    province = (order.province or "").upper()
    data = SaleIn(
        warehouse_code=settings.integration_warehouse, channel=SaleChannel.KAMERSHOES,
        external_ref=order.external_ref, province=province if province in PROVINCES else None,
        customer_name=order.customer_name, customer_email=order.customer_email, lines=sale_lines,
    )
    try:
        async with session.begin_nested():  # si la vente échoue, seule elle est annulée
            sale = await record_sale(session, data, SYSTEM_USER)
    except HTTPException as err:
        event.status, event.message = "failed", str(err.detail)
        return event
    event.status, event.sale_id, event.message = "applied", sale.id, f"Vente {sale.number} enregistrée"
    return event


async def receive_order(session: AsyncSession, payload: dict) -> IntegrationEvent:
    """Enregistre (ou retrouve) la commande puis l'applique. Idempotent : même ATK-… = même événement."""
    ref = str(payload.get("external_ref", ""))[:50]
    if not ref:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "external_ref manquant")
    # Création « si absente » : même si le site envoie deux fois la même commande au même instant,
    # une seule ligne existe, et le verrou fait attendre le second envoi.
    created = await session.scalar(
        insert(IntegrationEvent)
        .values(source=SOURCE, external_ref=ref, status="received", payload=payload, attempts=1)
        .on_conflict_do_nothing(index_elements=["source", "external_ref"])
        .returning(IntegrationEvent.id)
    )
    event = await session.scalar(select(IntegrationEvent).where(
        IntegrationEvent.source == SOURCE, IntegrationEvent.external_ref == ref)
        .with_for_update().execution_options(populate_existing=True))
    if created is None and event.status != "applied":
        event.payload, event.attempts = payload, event.attempts + 1
    await apply_event(session, event)
    await session.commit()
    return event
