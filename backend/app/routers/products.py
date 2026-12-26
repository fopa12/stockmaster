from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.database import get_session
from app.deps import get_current_user, require_roles, sees_finance
from app.models import Category, Product, ProductVariant, Role, StockLevel, Supplier, User
from app.schemas import (
    ProductCreate, ProductList, ProductOut, ProductUpdate,
    StockByWarehouse, VariantCreate, VariantOut,
)
from app.sizes import SIZES_BY_SYSTEM, make_sku, second_size

router = APIRouter(prefix="/products", tags=["Produits"], dependencies=[Depends(get_current_user)])

# Seuls l'admin et le gérant modifient le catalogue et les prix
can_edit = require_roles(Role.MANAGER)


# ---------- Outils internes ----------

async def _load_product(session: AsyncSession, product_id: int) -> Product:
    product = await session.scalar(
        select(Product)
        .where(Product.id == product_id)
        .options(selectinload(Product.category), selectinload(Product.variants))
    )
    if not product:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Produit introuvable")
    return product


def _size_order(v: ProductVariant):
    """Tri numérique des tailles : 90 avant 100, 41 avant 42."""
    try:
        return (0, float(v.size_eu))
    except (TypeError, ValueError):
        return (1, 0.0)


async def _to_out(session: AsyncSession, products: list[Product], finance: bool = True) -> list[ProductOut]:
    """Ajoute le stock par entrepôt et la marge à chaque produit (coût et marge masqués si finance=False)."""
    variant_ids = [v.id for p in products for v in p.variants]
    levels: dict[int, list[StockLevel]] = {}
    if variant_ids:
        rows = await session.scalars(
            select(StockLevel)
            .where(StockLevel.variant_id.in_(variant_ids))
            .options(selectinload(StockLevel.warehouse))
        )
        for lvl in rows:
            levels.setdefault(lvl.variant_id, []).append(lvl)

    result = []
    for p in products:
        variants_out = []
        for v in sorted(p.variants, key=_size_order):
            stock = [
                StockByWarehouse(
                    warehouse_code=l.warehouse.code, quantity=l.quantity,
                    reserved=l.reserved, available=l.quantity - l.reserved,
                )
                for l in levels.get(v.id, [])
            ]
            vo = VariantOut.model_validate(v)
            vo.stock = stock
            vo.total_available = sum(s.available for s in stock)
            variants_out.append(vo)

        margin = float((p.sale_price - p.cost_price) / p.sale_price * 100) if p.sale_price else 0.0
        result.append(ProductOut(
            id=p.id, code=p.code, name=p.name, name_en=p.name_en, description=p.description,
            category=p.category, supplier_id=p.supplier_id, cost_price=p.cost_price if finance else None,
            sale_price=p.sale_price, margin_percent=round(margin, 1) if finance else None, is_active=p.is_active,
            variants=variants_out, total_available=sum(v.total_available for v in variants_out),
        ))
    return result


async def _check_refs(session: AsyncSession, category_id: int | None, supplier_id: int | None):
    if category_id is not None and not await session.get(Category, category_id):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Catégorie inconnue")
    if supplier_id is not None and not await session.get(Supplier, supplier_id):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Fournisseur inconnu")


def _check_sizes(category: Category, sizes: list[str]):
    """Les tailles doivent correspondre à la catégorie (pointures, cm de ceinture ou taille unique)."""
    allowed = SIZES_BY_SYSTEM.get(category.size_system, [])
    if not allowed and sizes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"{category.name} : taille unique, pas de tailles à choisir")
    wrong = [s for s in sizes if s not in allowed]
    if wrong:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            f"Taille(s) invalide(s) pour {category.name} : {', '.join(wrong)}. "
                            f"Possibles : {', '.join(allowed)}")


# ---------- Routes ----------

@router.get("", response_model=ProductList)
async def list_products(
    q: str | None = Query(None, description="Recherche dans le nom ou le code"),
    category_id: int | None = None,
    active_only: bool = True,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_session),
):
    query = select(Product)
    if q:
        like = f"%{q}%"
        query = query.where(or_(Product.name.ilike(like), Product.code.ilike(like), Product.name_en.ilike(like)))
    if category_id:
        query = query.where(Product.category_id == category_id)
    if active_only:
        query = query.where(Product.is_active.is_(True))

    total = await session.scalar(select(func.count()).select_from(query.subquery()))
    products = (await session.scalars(
        query.order_by(Product.name).offset(skip).limit(limit)
        .options(selectinload(Product.category), selectinload(Product.variants))
    )).all()
    return ProductList(total=total, items=await _to_out(session, list(products), sees_finance(user)))


@router.get("/{product_id}", response_model=ProductOut)
async def get_product(product_id: int, user: User = Depends(get_current_user),
                      session: AsyncSession = Depends(get_session)):
    product = await _load_product(session, product_id)
    return (await _to_out(session, [product], sees_finance(user)))[0]


@router.post("", response_model=ProductOut, status_code=status.HTTP_201_CREATED)
async def create_product(data: ProductCreate, _: User = Depends(can_edit), session: AsyncSession = Depends(get_session)):
    code = data.code.upper()
    if await session.scalar(select(Product).where(Product.code == code)):
        raise HTTPException(status.HTTP_409_CONFLICT, f"Le code {code} existe déjà")
    await _check_refs(session, data.category_id, data.supplier_id)
    category = await session.get(Category, data.category_id)
    _check_sizes(category, data.sizes_eu)

    product = Product(**data.model_dump(exclude={"code", "sizes_eu", "reorder_level"}), code=code)
    # Une variante par taille ; aucune taille = taille unique (sacs, portefeuilles)
    for size in data.sizes_eu or [None]:
        product.variants.append(ProductVariant(
            sku=make_sku(code, size), size_eu=size, size_us=second_size(size, category.size_system),
            reorder_level=data.reorder_level,
        ))
    session.add(product)
    await session.commit()
    return (await _to_out(session, [await _load_product(session, product.id)]))[0]


@router.patch("/{product_id}", response_model=ProductOut)
async def update_product(product_id: int, data: ProductUpdate, _: User = Depends(can_edit), session: AsyncSession = Depends(get_session)):
    product = await _load_product(session, product_id)
    changes = data.model_dump(exclude_unset=True)
    await _check_refs(session, changes.get("category_id"), changes.get("supplier_id"))
    if "category_id" in changes and changes["category_id"] != product.category_id:
        new_cat = await session.get(Category, changes["category_id"])
        if new_cat.size_system != product.category.size_system:
            raise HTTPException(status.HTTP_400_BAD_REQUEST,
                                "Ces deux catégories n'utilisent pas les mêmes tailles : crée plutôt un nouveau produit")

    cost = changes.get("cost_price", product.cost_price)
    price = changes.get("sale_price", product.sale_price)
    if price < cost:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Le prix de vente est inférieur au coût de revient")

    for field, value in changes.items():
        setattr(product, field, value)
    await session.commit()
    session.expire_all()
    return (await _to_out(session, [await _load_product(session, product_id)]))[0]


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
async def deactivate_product(product_id: int, _: User = Depends(can_edit), session: AsyncSession = Depends(get_session)):
    """On ne supprime jamais un produit (l'historique des ventes en dépend) : on le désactive."""
    product = await _load_product(session, product_id)
    product.is_active = False
    await session.commit()


@router.post("/{product_id}/variants", response_model=VariantOut, status_code=status.HTTP_201_CREATED)
async def add_variant(product_id: int, data: VariantCreate, _: User = Depends(can_edit), session: AsyncSession = Depends(get_session)):
    """Ajouter une pointure à un modèle existant (ex. le 46)."""
    product = await _load_product(session, product_id)
    _check_sizes(product.category, [data.size_eu] if data.size_eu else [])
    sku = make_sku(product.code, data.size_eu)
    if await session.scalar(select(ProductVariant).where(ProductVariant.sku == sku)):
        raise HTTPException(status.HTTP_409_CONFLICT, f"La pointure existe déjà ({sku})")
    variant = ProductVariant(
        product_id=product.id, sku=sku, size_eu=data.size_eu,
        size_us=second_size(data.size_eu, product.category.size_system), reorder_level=data.reorder_level,
    )
    session.add(variant)
    await session.commit()
    return VariantOut.model_validate(variant)
