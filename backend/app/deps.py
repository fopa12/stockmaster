"""Dépendances FastAPI : qui est connecté, et a-t-il le droit ?"""
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.models import Role, User
from app.security import decode_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    session: AsyncSession = Depends(get_session),
) -> User:
    unauthorized = HTTPException(
        status.HTTP_401_UNAUTHORIZED, "Session invalide ou expirée, reconnecte-toi",
        headers={"WWW-Authenticate": "Bearer"},
    )
    payload = decode_token(token)
    if not payload or not payload.get("sub", "").isdigit():
        raise unauthorized
    user = await session.get(User, int(payload["sub"]))
    if not user or not user.is_active:
        raise unauthorized
    return user


def sees_finance(user: User) -> bool:
    """Coûts, marges et bénéfices : réservés à l'administrateur et au gérant (vérifié côté serveur)."""
    return user.role in (Role.ADMIN, Role.MANAGER)


def require_roles(*roles: Role):
    """Usage : user: User = Depends(require_roles(Role.ADMIN, Role.MANAGER)). L'admin passe toujours."""
    async def checker(user: User = Depends(get_current_user)) -> User:
        if user.role != Role.ADMIN and user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Ton rôle ne permet pas cette action")
        return user
    return checker
