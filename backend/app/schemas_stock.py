"""Schémas des opérations de stock."""
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field, model_validator

from app.models import MovementType


class Line(BaseModel):
    sku: str = Field(examples=["BONANJO-42"])
    quantity: int = Field(gt=0, examples=[10])


class ReceiveLine(Line):
    unit_cost: Decimal | None = Field(None, ge=0, max_digits=10, decimal_places=2)


class ReceiveIn(BaseModel):
    """Réception : production terminée à l'atelier ou livraison d'un fournisseur."""
    warehouse_code: str = Field(examples=["DLA"])
    reference: str | None = Field(None, max_length=100, examples=["PROD-2026-12-01"])
    note: str | None = None
    lines: list[ReceiveLine] = Field(min_length=1)


class TransferIn(BaseModel):
    """Transfert entre entrepôts, ex. envoi Douala -> Winnipeg."""
    from_warehouse: str = Field(examples=["DLA"])
    to_warehouse: str = Field(examples=["WPG"])
    reference: str | None = Field(None, max_length=100, examples=["ENVOI-2026-12"])
    note: str | None = None
    lines: list[Line] = Field(min_length=1)

    @model_validator(mode="after")
    def check(self):
        if self.from_warehouse.upper() == self.to_warehouse.upper():
            raise ValueError("L'entrepôt de départ et d'arrivée sont identiques")
        return self


class AdjustIn(BaseModel):
    """Inventaire : on saisit la quantité réellement comptée, le système calcule l'écart."""
    warehouse_code: str = Field(examples=["WPG"])
    sku: str = Field(examples=["BONANJO-42"])
    counted_quantity: int = Field(ge=0, examples=[7])
    reason: str = Field(min_length=3, max_length=500, examples=["Inventaire mensuel"])


class LevelOut(BaseModel):
    sku: str
    warehouse_code: str
    quantity: int
    reserved: int
    available: int


class OperationOut(BaseModel):
    message: str
    levels: list[LevelOut]


class MovementOut(BaseModel):
    id: int
    created_at: datetime
    type: MovementType
    sku: str
    warehouse_code: str
    quantity: int
    unit_cost: Decimal | None
    reference: str | None
    note: str | None
    user_name: str | None = None


class AlertOut(BaseModel):
    sku: str
    product_name: str
    size_eu: str | None
    warehouse_code: str
    available: int
    reorder_level: int
