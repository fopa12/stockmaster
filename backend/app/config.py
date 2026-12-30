import os
from pathlib import Path

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent  # dossier backend, où qu'on lance l'application


class Settings(BaseSettings):
    """Lit les réglages dans le fichier .env en local, ou dans les variables d'environnement de Vercel."""
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str
    secret_key: str = "change-moi"
    access_token_expire_minutes: int = 60

    # Limite des tentatives de connexion
    login_max_failures: int = 5        # par e-mail
    login_max_failures_ip: int = 20    # par adresse IP (plusieurs e-mails essayés)
    login_window_minutes: int = 15

    # Pooler de connexions (Supabase / Neon en ligne). Vide = détection automatique.
    db_pooler: bool | None = None

    # Version de démonstration publique (données fictives remises à zéro chaque nuit)
    demo_mode: bool = False
    cron_secret: str | None = None   # Vercel l'envoie à la tâche planifiée de remise à zéro
    allowed_origins: str = ""        # adresses d'interfaces autorisées en plus (séparées par des virgules)

    # Intégration avec la boutique Kamershoes : secret partagé pour signer les commandes envoyées par le site
    kamershoes_webhook_secret: str | None = None
    integration_warehouse: str = "WPG"   # entrepôt d'où partent les commandes en ligne
    # Adresse de l'API de la boutique : StockMaster y envoie le stock disponible de WPG (vide = désactivé)
    kamershoes_api_url: str | None = None

    # CRM ClientFlow : les ventes directes y sont envoyées, signées (vide = désactivé).
    # Le secret doit être IDENTIQUE à STOCKMASTER_WEBHOOK_SECRET côté ClientFlow.
    clientflow_url: str | None = None
    clientflow_webhook_secret: str | None = None

    # DataVision (analyse) : export en lecture seule, sans nom ni e-mail (vide = fermé).
    datavision_secret: str | None = None      # IDENTIQUE à STOCKMASTER_SECRET côté DataVision
    customer_key_secret: str | None = None    # anonymise les clients ; IDENTIQUE dans ClientFlow, jamais donné à DataVision

    # Informations imprimées sur les factures
    company_name: str = "Kamershoes Canada"
    company_address: str = "Winnipeg (Manitoba), Canada"  # séparer les lignes par |
    gst_number: str | None = None  # numéro TPS/TVH, une fois inscrit auprès de l'ARC
    business_timezone: str = "America/Winnipeg"  # fuseau des journées et des mois dans les rapports
    logo_path: str = "logo.png"  # chemin depuis le dossier backend ; absent = pas de logo

    @field_validator("database_url")
    @classmethod
    def use_asyncpg(cls, v: str) -> str:
        """
        Accepte l'adresse telle que Supabase ou Neon la donne et l'adapte au pilote asyncpg :
        postgresql:// -> postgresql+asyncpg://, sslmode=… -> ssl=…, channel_binding retiré (non géré par asyncpg).
        """
        v = v.strip()
        for prefix in ("postgresql://", "postgres://"):
            if v.startswith(prefix):
                v = "postgresql+asyncpg://" + v[len(prefix):]
        if "?" in v:
            base, query = v.split("?", 1)
            params = []
            for part in query.split("&"):
                key = part.split("=", 1)[0]
                if key == "channel_binding" or not part:
                    continue
                params.append("ssl=" + part.split("=", 1)[1] if key == "sslmode" else part)
            v = base + ("?" + "&".join(params) if params else "")
        return v

    @model_validator(mode="after")
    def refuse_weak_secret_online(self):
        if os.environ.get("VERCEL") and (self.secret_key == "change-moi" or len(self.secret_key) < 32):
            raise ValueError("SECRET_KEY absente ou trop courte : ajoute-la dans les variables d'environnement Vercel")
        return self

    @property
    def use_db_pooler(self) -> bool:
        if self.db_pooler is not None:
            return self.db_pooler
        url = self.database_url
        return "pooler.supabase.com" in url or "-pooler." in url or bool(os.environ.get("VERCEL"))

    @property
    def cors_origins(self) -> list[str]:
        local = ["http://localhost:5173", "http://127.0.0.1:5173"]
        return local + [o.strip().rstrip("/") for o in self.allowed_origins.split(",") if o.strip()]

    @property
    def logo_file(self) -> Path:
        path = Path(self.logo_path)
        return path if path.is_absolute() else BACKEND_DIR / path


settings = Settings()
