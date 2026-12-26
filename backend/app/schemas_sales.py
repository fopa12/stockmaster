from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.models import SaleChannel, SaleStatus
from app.taxes import PROVINCES


class SaleLineIn(BaseModel):
    sku: str = Field(examples=["BONANJO-42"])
    quantity: int = Field(gt=0, le=1000, examples=[1])
    unit_price: Decimal | None = Field(
        None, gt=0, max_digits=10, decimal_places=2,
        description="Laisser vide = prix du catalogue. Prix différent : admin et gérant seulement.",
    )


class SaleIn(BaseModel):
    warehouse_code: str = Field("WPG", examples=["WPG"])
    channel: SaleChannel = SaleChannel.STORE
    external_ref: str | None = Field(None, max_length=50, description="Ex. ATK-0042 : empêche d'enregistrer 2 fois la même commande")
    province: str | None = Field(None, description="Province de livraison : détermine les taxes. Vide = export, sans taxe")
    customer_name: str | None = Field(None, max_length=150)
    customer_email: EmailStr | None = None
    lines: list[SaleLineIn] = Field(min_length=1, max_length=100)

    @field_validator("province")
    @classmethod
    def check_province(cls, v):
        if v is None or v == "":
            return None
        v = v.upper()
        if v not in PROVINCES:
            raise ValueError(f"Province inconnue. Valeurs possibles : {', '.join(PROVINCES)}")
        return v


class SaleItemOut(BaseModel):
    sku: str
    product_name: str
    size_eu: str | None
    quantity: int
    unit_price: Decimal
    unit_cost: Decimal | None  # masqué pour le vendeur et le magasinier
    line_total: Decimal
    line_profit: Decimal | None


class SaleOut(BaseModel):
    id: int
    number: str
    channel: SaleChannel
    status: SaleStatus
    external_ref: str | None
    customer_name: str | None
    customer_email: str | None
    province: str | None
    subtotal: Decimal
    gst: Decimal
    pst: Decimal
    hst: Decimal
    total: Decimal
    cost_total: Decimal | None
    gross_profit: Decimal | None
    margin_percent: float | None
    seller_name: str | None
    created_at: datetime
    items: list[SaleItemOut]


class SaleSummary(BaseModel):
    id: int
    number: str
    channel: SaleChannel
    status: SaleStatus
    customer_name: str | None
    province: str | None
    total: Decimal
    gross_profit: Decimal | None
    created_at: datetime


class CancelIn(BaseModel):
    reason: str = Field(min_length=3, max_length=500, examples=["Client a annulé"])


class TopProduct(BaseModel):
    product_name: str
    quantity: int
    revenue: Decimal
    profit: Decimal


class ProfitReport(BaseModel):
    date_from: datetime | None
    date_to: datetime | None
    sales_count: int
    revenue: Decimal          # chiffre d'affaires hors taxes
    cost: Decimal             # coût des marchandises vendues
    gross_profit: Decimal
    margin_percent: float
    taxes_collected: Decimal  # à reverser à l'État : ce n'est PAS un revenu
    by_channel: dict[str, Decimal]
    top_products: list[TopProduct]
