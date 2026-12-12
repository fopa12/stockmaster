"""
Protection contre les essais de mots de passe à répétition.
Les échecs sont comptés dans la base (et non en mémoire) : sur Vercel, chaque requête peut
arriver sur une machine différente, un compteur en mémoire ne protégerait rien.
"""
import math
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request, status
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import LoginAttempt


def client_ip(request: Request) -> str:
    """Vercel place l'adresse réelle du visiteur en tête de X-Forwarded-For."""
    forwarded = request.headers.get("x-forwarded-for", "")
    ip = forwarded.split(",")[0].strip() or request.headers.get("x-real-ip", "")
    return (ip or (request.client.host if request.client else "inconnue"))[:64]


async def check_not_blocked(session: AsyncSession, email: str, ip: str) -> None:
    """Refuse (429) avant même de vérifier le mot de passe si trop d'échecs récents."""
    since = datetime.now(timezone.utc) - timedelta(minutes=settings.login_window_minutes)
    for column, value, limit in (
        (LoginAttempt.email, email, settings.login_max_failures),
        (LoginAttempt.ip, ip, settings.login_max_failures_ip),
    ):
        count, oldest = (await session.execute(
            select(func.count(LoginAttempt.id), func.min(LoginAttempt.created_at))
            .where(column == value, LoginAttempt.created_at >= since)
        )).one()
        if count >= limit:
            unlock = oldest + timedelta(minutes=settings.login_window_minutes)
            wait = max(1, math.ceil((unlock - datetime.now(timezone.utc)).total_seconds() / 60))
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                f"Trop de tentatives de connexion. Réessaie dans {wait} minute{'s' if wait > 1 else ''}.",
                headers={"Retry-After": str(wait * 60)},
            )


async def record_failure(session: AsyncSession, email: str, ip: str) -> None:
    session.add(LoginAttempt(email=email, ip=ip))
    # Ménage : on ne garde pas les vieux échecs indéfiniment
    await session.execute(delete(LoginAttempt).where(
        LoginAttempt.created_at < datetime.now(timezone.utc) - timedelta(days=1)))
    await session.commit()


async def clear_failures(session: AsyncSession, email: str) -> None:
    await session.execute(delete(LoginAttempt).where(LoginAttempt.email == email))
    await session.commit()
