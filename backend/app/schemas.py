"""Schémas Pydantic : ce que l'API accepte et renvoie (validation automatique)."""
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- Référentiels ----------

class CategoryOut(ORM):
    id: int
    name: str
    name_en: str | None
    size_system: str


class WarehouseOut(ORM):
    id: int
    code: str
    name: str
    city: str
    country: str


# ---------- Variantes (pointures) ----------

class StockByWarehouse(BaseModel):
    warehouse_code: str
    quantity: int
    reserved: int
    available: int


class VariantOut(ORM):
    id: int
    sku: str
    size_eu: str | None
    size_us: str | None
    reorder_level: int
    is_active: bool
    stock: list[StockByWarehouse] = []
    total_available: int = 0


class VariantCreate(BaseModel):
    size_eu: str | None = Field(None, max_length=10, examples=["42"])
    reorder_level: int = Field(2, ge=0)


# ---------- Produits ----------

class ProductBase(BaseModel):
    name: str = Field(min_length=2, max_length=150, examples=["Bonanjo"])
    name_en: str | None = Field(None, max_length=150)
    description: str | None = None
    category_id: int
    supplier_id: int | None = None
    cost_price: Decimal = Field(ge=0, max_digits=10, decimal_places=2, examples=["45.00"])
    sale_price: Decimal = Field(gt=0, max_digits=10, decimal_places=2, examples=["124.99"])


class ProductCreate(ProductBase):
    code: str = Field(min_length=2, max_length=30, pattern=r"^[A-Za-z0-9-]+$", examples=["BONANJO"])
    sizes_eu: list[str] = Field(default_factory=list, examples=[["41", "42", "43", "44", "45"]],
                                description="Pointures EU, ou tailles de ceinture en cm. Vide = taille unique")
    reorder_level: int = Field(2, ge=0)

    @model_validator(mode="after")
    def check(self):
        if self.sale_price < self.cost_price:
            raise ValueError("Le prix de vente est inférieur au coût de revient")
        if len(set(self.sizes_eu)) != len(self.sizes_eu):
            raise ValueError("Une pointure est en double")
        return self


class ProductUpdate(BaseModel):
    """Tous les champs sont facultatifs : on ne modifie que ce qui est envoyé."""
    name: str | None = Field(None, min_length=2, max_length=150)
    name_en: str | None = None
    description: str | None = None
    category_id: int | None = None
    supplier_id: int | None = None
    cost_price: Decimal | None = Field(None, ge=0, max_digits=10, decimal_places=2)
    sale_price: Decimal | None = Field(None, gt=0, max_digits=10, decimal_places=2)
    is_active: bool | None = None


class ProductOut(ORM):
    id: int
    code: str
    name: str
    name_en: str | None
    description: str | None
    category: CategoryOut
    supplier_id: int | None
    cost_price: Decimal | None  # masqué (None) pour le vendeur et le magasinier
    sale_price: Decimal
    margin_percent: float | None
    is_active: bool
    total_available: int = 0
    variants: list[VariantOut] = []


class ProductList(BaseModel):
    total: int
    items: list[ProductOut]
