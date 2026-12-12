"""Configuration publique de l'interface et remise à zéro nocturne de la démo."""
import secrets

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_session
from app.demo import DEMO_PASSWORD, DEMO_USERS, build_demo
from app.models import Role

router = APIRouter(tags=["Démo"])

ROLE_FR = {Role.ADMIN: "Administrateur", Role.MANAGER: "Gérant", Role.SELLER: "Vendeur", Role.STOREKEEPER: "Magasinier"}


@router.get("/config")
async def public_config():
    """Lu par l'écran de connexion : affiche les comptes de démo s'il s'agit de la version de démonstration."""
    if not settings.demo_mode:
        return {"demo": False}
    return {
        "demo": True,
        "accounts": [
            {"label": ROLE_FR[u["role"]], "email": u["email"], "password": DEMO_PASSWORD}
            for u in DEMO_USERS if u["public"]
        ],
    }


@router.get("/demo/reset", include_in_schema=False)
async def reset_demo(authorization: str | None = Header(None), session: AsyncSession = Depends(get_session)):
    """Appelée chaque nuit par la tâche planifiée Vercel, qui envoie « Bearer CRON_SECRET »."""
    if not settings.demo_mode:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not Found")
    expected = f"Bearer {settings.cron_secret}" if settings.cron_secret else None
    if not expected or not authorization or not secrets.compare_digest(authorization, expected):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Non autorisé")
    return {"status": "ok", **(await build_demo(session))}
