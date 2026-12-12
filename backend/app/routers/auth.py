from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.database import get_session
from app.deps import get_current_user, require_roles
from app.models import Role, User
from app.security import create_access_token, hash_password, verify_password
from app.services.login_guard import check_not_blocked, clear_failures, client_ip, record_failure

router = APIRouter(tags=["Authentification et utilisateurs"])


def forbid_in_demo():
    """Dans la démo publique, les comptes sont partagés : on ne peut ni les créer, ni les modifier."""
    if settings.demo_mode:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Désactivé dans la démo : les comptes sont partagés par tous les visiteurs")


# ---------- Schémas ----------

class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    full_name: str
    role: Role
    language: str
    is_active: bool


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=150)
    password: str = Field(min_length=8, max_length=72)
    role: Role = Role.SELLER
    language: str = Field("fr", pattern="^(fr|en)$")


class UserUpdate(BaseModel):
    full_name: str | None = Field(None, min_length=2, max_length=150)
    role: Role | None = None
    language: str | None = Field(None, pattern="^(fr|en)$")
    is_active: bool | None = None
    new_password: str | None = Field(None, min_length=8, max_length=72)


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=72)


# ---------- Connexion ----------

@router.post("/auth/login", response_model=Token)
async def login(
    request: Request,
    form: OAuth2PasswordRequestForm = Depends(),
    session: AsyncSession = Depends(get_session),
):
    """Le champ « username » reçoit l'adresse e-mail. 5 échecs en 15 minutes bloquent le compte (429)."""
    email = form.username.lower().strip()
    ip = client_ip(request)
    await check_not_blocked(session, email, ip)

    user = await session.scalar(select(User).where(func.lower(User.email) == email))
    # Même message que le compte existe ou non : on ne révèle pas quels e-mails sont inscrits
    if not user or not verify_password(form.password, user.hashed_password):
        await record_failure(session, email, ip)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "E-mail ou mot de passe incorrect")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Compte désactivé")
    await clear_failures(session, email)
    return Token(access_token=create_access_token(user.id, user.role.value))


@router.get("/auth/me", response_model=UserOut)
async def me(user: User = Depends(get_current_user)):
    return user


@router.post("/auth/me/password", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(forbid_in_demo)])
async def change_my_password(
    data: PasswordChange,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    if not verify_password(data.current_password, user.hashed_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Mot de passe actuel incorrect")
    user.hashed_password = hash_password(data.new_password)
    session.add(user)
    await session.commit()


# ---------- Gestion des utilisateurs (admin) ----------

@router.get("/users", response_model=list[UserOut])
async def list_users(
    _: User = Depends(require_roles(Role.ADMIN)),
    session: AsyncSession = Depends(get_session),
):
    return (await session.scalars(select(User).order_by(User.full_name))).all()


@router.post("/users", response_model=UserOut, status_code=status.HTTP_201_CREATED, dependencies=[Depends(forbid_in_demo)])
async def create_user(
    data: UserCreate,
    _: User = Depends(require_roles(Role.ADMIN)),
    session: AsyncSession = Depends(get_session),
):
    email = data.email.lower()
    if await session.scalar(select(User).where(func.lower(User.email) == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Cet e-mail est déjà utilisé")
    user = User(
        email=email, full_name=data.full_name, role=data.role,
        language=data.language, hashed_password=hash_password(data.password),
    )
    session.add(user)
    await session.commit()
    return user


@router.patch("/users/{user_id}", response_model=UserOut, dependencies=[Depends(forbid_in_demo)])
async def update_user(
    user_id: int,
    data: UserUpdate,
    admin: User = Depends(require_roles(Role.ADMIN)),
    session: AsyncSession = Depends(get_session),
):
    user = await session.get(User, user_id)
    if not user:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Utilisateur introuvable")
    changes = data.model_dump(exclude_unset=True)

    # Garde-fou : l'admin ne peut pas se bloquer lui-même
    if user.id == admin.id and (changes.get("is_active") is False or changes.get("role", Role.ADMIN) != Role.ADMIN):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Tu ne peux pas retirer tes propres droits d'admin")

    if "new_password" in changes:
        user.hashed_password = hash_password(changes.pop("new_password"))
    for field, value in changes.items():
        setattr(user, field, value)
    await session.commit()
    return user
