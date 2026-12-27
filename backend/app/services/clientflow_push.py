"""
Ventes directes StockMaster -> ClientFlow (CRM).

Après une vente en boutique, StockMaster envoie à ClientFlow un message signé : le client, les articles
et le prix payé. Le CRM complète la fiche du client. Une vente annulée est envoyée aussi, pour que les
totaux du client restent justes.

- Les commandes du site ne passent PAS par ici : Kamershoes les envoie lui-même à ClientFlow.
- Les coûts et les marges ne sont jamais envoyés : le CRM n'en a pas besoin.
- Cet envoi ne fait JAMAIS échouer une vente. Une vente non transmise peut être renvoyée sans doublon
  avec la route /sales/{id}/sync-clientflow.
- Sans CLIENTFLOW_URL ou CLIENTFLOW_WEBHOOK_SECRET, rien n'est envoyé : c'est le cas de la démo.
"""
import asyncio
import json
import time
import urllib.error
import urllib.request

from app.config import settings
from app.models import Sale, SaleChannel, SaleStatus
from app.services.integration import sign

TIMEOUT_SECONDS = 6
PATH = "/api/integrations/stockmaster/orders"


def configured() -> bool:
    return bool(settings.clientflow_url and settings.clientflow_webhook_secret and not settings.demo_mode)


def build_payload(sale: Sale) -> dict:
    """La vente doit être chargée avec ses articles, leurs variantes et leurs produits."""
    lines = []
    for item in sale.items:
        label = item.variant.product.name + (f" · {item.variant.size_eu}" if item.variant.size_eu else "")
        lines.append({"label": label[:200], "sku": item.variant.sku, "quantity": item.quantity,
                      "unit_price": str(item.unit_price)})
    return {
        "external_ref": sale.number,
        "status": "paid" if sale.status == SaleStatus.CONFIRMED else "cancelled",
        "customer_name": sale.customer_name,
        "customer_email": sale.customer_email,
        "province": sale.province,
        "purchased_at": sale.created_at.isoformat(),
        "lines": lines,
    }


def _post(url: str, secret: str, payload: dict) -> tuple[bool, str]:
    body = json.dumps(payload).encode()
    timestamp = str(int(time.time()))
    request = urllib.request.Request(url, data=body, method="POST", headers={
        "Content-Type": "application/json",
        "X-ClientFlow-Timestamp": timestamp,
        "X-ClientFlow-Signature": sign(secret, timestamp, body),
    })
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            data = json.loads(response.read() or b"{}")
            return data.get("status") != "failed", f"{data.get('status')} : {data.get('message')}"
    except urllib.error.HTTPError as err:
        return False, f"HTTP {err.code} : {err.read()[:200].decode(errors='replace')}"
    except Exception as err:  # réseau, délai dépassé…
        return False, f"{type(err).__name__} : {err}"


async def push_sale(sale: Sale) -> tuple[bool, str]:
    """À appeler APRÈS le commit. Ne lève jamais d'erreur."""
    if not configured():
        return False, "ClientFlow non configuré"
    if sale.channel != SaleChannel.STORE:
        return False, "Commande du site : Kamershoes l'envoie lui-même à ClientFlow"
    try:
        url = settings.clientflow_url.rstrip("/") + PATH
        ok, detail = await asyncio.to_thread(_post, url, settings.clientflow_webhook_secret, build_payload(sale))
    except Exception as err:
        ok, detail = False, f"{type(err).__name__} : {err}"
    print(f"{'🔗' if ok else '⚠️'} [CLIENTFLOW] {sale.number} -> {detail}")
    return ok, detail
