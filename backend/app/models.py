"""
StockMaster - Modèle de données (étape 1)
SQLAlchemy 2.0 (async compatible) + PostgreSQL
"""
from datetime import datetime
from decimal import Decimal
import enum

from sqlalchemy import (
    JSON, String, Text, Integer, Numeric, Boolean, DateTime, ForeignKey,
    Enum, UniqueConstraint, CheckConstraint, func,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


# ---------- Énumérations ----------

class Role(str, enum.Enum):
    ADMIN = "admin"            # tout
    MANAGER = "manager"        # rapports, fournisseurs, prix
    SELLER = "seller"          # ventes
    STOREKEEPER = "storekeeper"  # entrées, sorties, transferts


class MovementType(str, enum.Enum):
    PURCHASE_IN = "purchase_in"    # réception fournisseur / production atelier
    SALE_OUT = "sale_out"          # vente
    RETURN_IN = "return_in"        # retour client
    TRANSFER_OUT = "transfer_out"  # départ vers un autre entrepôt
    TRANSFER_IN = "transfer_in"    # arrivée depuis un autre entrepôt
    ADJUSTMENT = "adjustment"      # inventaire, casse, perte


class SaleChannel(str, enum.Enum):
    STORE = "store"              # vente directe
    KAMERSHOES = "kamershoes"    # boutique en ligne


class SaleStatus(str, enum.Enum):
    CONFIRMED = "confirmed"
    CANCELLED = "cancelled"
    REFUNDED = "refunded"


class ReservationStatus(str, enum.Enum):
    ACTIVE = "active"        # stock bloqué en attente de paiement
    CONSUMED = "consumed"    # paiement confirmé -> devenu une vente
    RELEASED = "released"    # annulée ou expirée


# ---------- Utilisateurs ----------

class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(150))
    role: Mapped[Role] = mapped_column(Enum(Role, name="user_role"), default=Role.SELLER)
    language: Mapped[str] = mapped_column(String(2), default="fr")  # fr | en
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# ---------- Entrepôts (Douala, Winnipeg, ...) ----------

class Warehouse(Base):
    __tablename__ = "warehouses"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(10), unique=True)  # ex. DLA, WPG
    name: Mapped[str] = mapped_column(String(100))
    city: Mapped[str] = mapped_column(String(100))
    country: Mapped[str] = mapped_column(String(2))  # CM, CA
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


# ---------- Catalogue ----------

class Category(Base):
    __tablename__ = "categories"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)  # Mocassins
    name_en: Mapped[str | None] = mapped_column(String(100))     # Loafers
    # Système de tailles : "shoe" (pointures EU), "belt" (tour de taille en cm), "none" (taille unique)
    size_system: Mapped[str] = mapped_column(String(10), default="none", server_default="none")


class Supplier(Base):
    __tablename__ = "suppliers"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(150))
    contact_name: Mapped[str | None] = mapped_column(String(150))
    email: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(50))
    country: Mapped[str | None] = mapped_column(String(2))
    notes: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Product(Base):
    """Un modèle (ex. Bonanjo). Les pointures sont des variantes."""
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(30), unique=True)   # ex. BONANJO
    name: Mapped[str] = mapped_column(String(150))
    name_en: Mapped[str | None] = mapped_column(String(150))
    description: Mapped[str | None] = mapped_column(Text)
    category_id: Mapped[int] = mapped_column(ForeignKey("categories.id"))
    supplier_id: Mapped[int | None] = mapped_column(ForeignKey("suppliers.id"))
    cost_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))  # coût de revient, CAD
    sale_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))  # prix de vente, CAD
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    category: Mapped[Category] = relationship()
    supplier: Mapped[Supplier | None] = relationship()
    variants: Mapped[list["ProductVariant"]] = relationship(back_populates="product")


class ProductVariant(Base):
    """Une pointure précise d'un modèle = une ligne de stock. SKU = clé partagée avec Kamershoes."""
    __tablename__ = "product_variants"

    id: Mapped[int] = mapped_column(primary_key=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"))
    sku: Mapped[str] = mapped_column(String(50), unique=True, index=True)  # ex. BONANJO-42
    size_eu: Mapped[str | None] = mapped_column(String(10))  # vide pour les sacs
    size_us: Mapped[str | None] = mapped_column(String(10))
    reorder_level: Mapped[int] = mapped_column(Integer, default=2)  # seuil d'alerte rupture
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    product: Mapped[Product] = relationship(back_populates="variants")


# ---------- Stock ----------

class StockLevel(Base):
    """Quantité actuelle d'une variante dans un entrepôt."""
    __tablename__ = "stock_levels"
    __table_args__ = (
        UniqueConstraint("variant_id", "warehouse_id"),
        CheckConstraint("quantity >= 0", name="ck_stock_quantity_positive"),
        CheckConstraint("reserved >= 0 AND reserved <= quantity", name="ck_stock_reserved_valid"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    variant_id: Mapped[int] = mapped_column(ForeignKey("product_variants.id", ondelete="CASCADE"))
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"))
    quantity: Mapped[int] = mapped_column(Integer, default=0)  # physiquement présent
    reserved: Mapped[int] = mapped_column(Integer, default=0)  # bloqué par des paniers en paiement
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    variant: Mapped[ProductVariant] = relationship()
    warehouse: Mapped[Warehouse] = relationship()

    @property
    def available(self) -> int:
        return self.quantity - self.reserved


class StockMovement(Base):
    """Journal immuable : chaque changement de stock laisse une trace."""
    __tablename__ = "stock_movements"
    __table_args__ = (CheckConstraint("quantity <> 0", name="ck_movement_not_zero"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    variant_id: Mapped[int] = mapped_column(ForeignKey("product_variants.id"))
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"))
    type: Mapped[MovementType] = mapped_column(Enum(MovementType, name="movement_type"))
    quantity: Mapped[int] = mapped_column(Integer)  # + entrée, - sortie
    unit_cost: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    reference: Mapped[str | None] = mapped_column(String(100), index=True)  # ex. ATK-0042, BL-2026-01
    note: Mapped[str | None] = mapped_column(Text)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


# ---------- Ventes ----------

class Sale(Base):
    __tablename__ = "sales"

    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(30), unique=True)  # ex. SM-2026-00001
    channel: Mapped[SaleChannel] = mapped_column(Enum(SaleChannel, name="sale_channel"))
    external_ref: Mapped[str | None] = mapped_column(String(50), unique=True)  # ex. ATK-0042 (anti-doublon)
    status: Mapped[SaleStatus] = mapped_column(Enum(SaleStatus, name="sale_status"), default=SaleStatus.CONFIRMED)
    customer_name: Mapped[str | None] = mapped_column(String(150))
    customer_email: Mapped[str | None] = mapped_column(String(255))
    province: Mapped[str | None] = mapped_column(String(2))  # QC, ON, MB... -> calcul des taxes
    subtotal: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    gst: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=0)  # TPS
    pst: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=0)  # TVP / TVQ
    hst: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=0)  # TVH
    total: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)

    items: Mapped[list["SaleItem"]] = relationship(back_populates="sale", cascade="all, delete-orphan")


class SaleItem(Base):
    __tablename__ = "sale_items"
    __table_args__ = (CheckConstraint("quantity > 0", name="ck_sale_item_quantity"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    sale_id: Mapped[int] = mapped_column(ForeignKey("sales.id", ondelete="CASCADE"))
    variant_id: Mapped[int] = mapped_column(ForeignKey("product_variants.id"))
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"))
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(10, 2))  # prix figé au moment de la vente
    unit_cost: Mapped[Decimal] = mapped_column(Numeric(10, 2))   # coût figé -> calcul du bénéfice

    sale: Mapped[Sale] = relationship(back_populates="items")
    variant: Mapped[ProductVariant] = relationship()


# ---------- Réservations (intégration Kamershoes) ----------

class Reservation(Base):
    __tablename__ = "reservations"
    __table_args__ = (CheckConstraint("quantity > 0", name="ck_reservation_quantity"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    idempotency_key: Mapped[str] = mapped_column(String(100), unique=True)  # même requête 2x = 1 seule réservation
    external_ref: Mapped[str] = mapped_column(String(50), index=True)      # ex. ATK-0042
    variant_id: Mapped[int] = mapped_column(ForeignKey("product_variants.id"))
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"))
    quantity: Mapped[int] = mapped_column(Integer)
    status: Mapped[ReservationStatus] = mapped_column(
        Enum(ReservationStatus, name="reservation_status"), default=ReservationStatus.ACTIVE
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# ---------- Sécurité : tentatives de connexion échouées ----------

class LoginAttempt(Base):
    """Une ligne par échec de connexion. Sert à bloquer les essais de mots de passe à répétition."""
    __tablename__ = "login_attempts"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), index=True)
    ip: Mapped[str] = mapped_column(String(64), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)


# ---------- Intégration avec la boutique en ligne Kamershoes ----------

class IntegrationMapping(Base):
    """Fait correspondre un article du site (identifiant de variante Kamershoes) à un SKU de StockMaster."""
    __tablename__ = "integration_mappings"
    __table_args__ = (UniqueConstraint("source", "external_variant_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(30), default="kamershoes")
    external_variant_id: Mapped[str] = mapped_column(String(64))
    label: Mapped[str] = mapped_column(String(200))              # ex. « Bonanjo · 42 · Noir » tel qu'affiché sur le site
    variant_id: Mapped[int] = mapped_column(ForeignKey("product_variants.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    variant: Mapped[ProductVariant] = relationship()


class IntegrationEvent(Base):
    """Une commande reçue du site : son contenu brut, et ce que StockMaster en a fait."""
    __tablename__ = "integration_events"
    __table_args__ = (UniqueConstraint("source", "external_ref"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(30), default="kamershoes")
    external_ref: Mapped[str] = mapped_column(String(50))        # ex. ATK-0042
    status: Mapped[str] = mapped_column(String(20), index=True)  # applied | needs_mapping | failed
    payload: Mapped[dict] = mapped_column(JSON)
    message: Mapped[str | None] = mapped_column(Text)
    sale_id: Mapped[int | None] = mapped_column(ForeignKey("sales.id", ondelete="SET NULL"))
    attempts: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
