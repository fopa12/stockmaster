import unicodedata

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_session
from app.deps import get_current_user
from app.models import Category, Warehouse
from app.schemas import CategoryOut, WarehouseOut
from app.taxes import PROVINCE_NAMES, TAX_RATES, tax_labels

router = APIRouter(tags=["Référentiels"], dependencies=[Depends(get_current_user)])


@router.get("/categories", response_model=list[CategoryOut])
async def list_categories(session: AsyncSession = Depends(get_session)):
    return (await session.scalars(select(Category).order_by(Category.name))).all()


@router.get("/warehouses", response_model=list[WarehouseOut])
async def list_warehouses(session: AsyncSession = Depends(get_session)):
    return (await session.scalars(
        select(Warehouse).where(Warehouse.is_active.is_(True)).order_by(Warehouse.code)
    )).all()


@router.get("/provinces")
async def list_provinces():
    """Provinces et taux de taxe, pour afficher les taxes en direct dans la caisse."""
    return [
        {"code": code, "name": PROVINCE_NAMES[code], "gst": str(g), "pst": str(p), "hst": str(h),
         "labels": tax_labels(code)}
        for code, (g, p, h) in sorted(TAX_RATES.items(), key=lambda x: unicodedata.normalize("NFD", PROVINCE_NAMES[x[0]]))
    ]
