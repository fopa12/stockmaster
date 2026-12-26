"""
Synchronisation du stock StockMaster -> boutique Kamershoes.

Le site vend ce que contient l'entrepôt de Winnipeg (WPG). Dès que le stock disponible d'un article de
WPG change (réception, transfert, inventaire, vente, annulation, commande du site…), StockMaster envoie
au site la nouvelle quantité, pour chaque article associé (table integration_mappings).

Même sécurité que dans l'autre sens : message signé HMAC-SHA256 avec le secret partagé et horodaté.
Cet envoi ne fait JAMAIS échouer l'opération de stock : en cas de panne du site, l'erreur est notée et
le bouton « Synchroniser le stock du site » de l'écran Kamershoes renvoie tout.
Sans KAMERSHOES_API_URL (ou sans secret), rien n'est envoyé : c'est le cas de la démo.
"""
import asyncio
import json
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import IntegrationMapping, StockLevel, Warehouse
from app.services.integration import SOURCE, sign

TIMEOUT_SECONDS = 6
PATH = "/integrations/stockmaster/stock"


def configured() -> bool:
    return bool(settings.kamershoes_api_url and settings.kamershoes_webhook_secret)


def touched_variants(session: AsyncSession) -> set[tuple[int, int]]:
    """Articles modifiés pendant la requête : (variant_id, warehouse_id), notés par apply_movement."""
    return session.info.setdefault("touched_stock", set())


def _post(url: str, secret: str, payload: dict) -> tuple[bool, str]:
    body = json.dumps(payload).encode()
    timestamp = str(int(time.time()))
    req = urllib.request.Request(url, data=body, method="POST", headers={
        "Content-Type": "application/json",
        "X-StockMaster-Timestamp": timestamp,
        "X-StockMaster-Signature": sign(secret, timestamp, body),
    })
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
            data = json.loads(resp.read() or b"{}")
            return True, f"{data.get('updated', 0)} article(s) mis à jour sur le site"
    except urllib.error.HTTPError as err:
        return False, f"HTTP {err.code} : {err.read()[:200].decode(errors='replace')}"
    except Exception as err:  # réseau, délai dépassé…
        return False, f"{type(err).__name__} : {err}"


async def build_items(session: AsyncSession, variant_ids: set[int] | None = None) -> list[dict]:
    """Quantité disponible à WPG pour chaque article du site associé (tous, ou seulement ceux indiqués)."""
    wh = await session.scalar(select(Warehouse).where(Warehouse.code == settings.integration_warehouse))
    if wh is None:
        return []
    q = (
        select(IntegrationMapping.external_variant_id, StockLevel.quantity, StockLevel.reserved)
        .outerjoin(StockLevel, and_(StockLevel.variant_id == IntegrationMapping.variant_id,
                                    StockLevel.warehouse_id == wh.id))
        .where(IntegrationMapping.source == SOURCE)
    )
    if variant_ids is not None:
        if not variant_ids:
            return []
        q = q.where(IntegrationMapping.variant_id.in_(variant_ids))
    rows = await session.execute(q.order_by(IntegrationMapping.external_variant_id))
    return [{"external_variant_id": ext, "available": max((qty or 0) - (res or 0), 0)} for ext, qty, res in rows]


async def push(session: AsyncSession, variant_ids: set[int] | None = None) -> dict:
    """Envoie au site le stock disponible. Ne lève jamais d'erreur. Renvoie un petit compte rendu."""
    if not configured():
        return {"sent": 0, "ok": False, "detail": "Synchronisation du stock du site non configurée"}
    try:
        items = await build_items(session, variant_ids)
        if not items:
            return {"sent": 0, "ok": True, "detail": "Aucun article associé à synchroniser"}
        payload = {"source": "stockmaster", "warehouse": settings.integration_warehouse,
                   "sent_at": datetime.now(timezone.utc).isoformat(), "items": items}
        url = settings.kamershoes_api_url.rstrip("/") + PATH
        ok, detail = await asyncio.to_thread(_post, url, settings.kamershoes_webhook_secret, payload)
    except Exception as err:
        ok, detail, items = False, f"{type(err).__name__} : {err}", []
    print(f"{'🔗' if ok else '⚠️'} [STOCK -> SITE] {len(items)} article(s) : {detail}")
    return {"sent": len(items), "ok": ok, "detail": detail}


async def push_touched(session: AsyncSession) -> dict | None:
    """À appeler APRÈS le commit : envoie les articles de WPG modifiés par la requête."""
    touched = session.info.pop("touched_stock", set())
    if not touched or not configured():
        return None
    try:
        wh_id = await session.scalar(select(Warehouse.id).where(Warehouse.code == settings.integration_warehouse))
    except Exception:
        return None
    ids = {v for v, w in touched if w == wh_id}
    return await push(session, ids) if ids else None
