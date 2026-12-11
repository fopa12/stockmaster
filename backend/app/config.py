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

    # Pooler de connexions (Supabase en ligne). Vide = détection automatique.
    db_pooler: bool | None = None

    # Informations imprimées sur les factures
    company_name: str = "Kamershoes Canada"
    company_address: str = "Winnipeg (Manitoba), Canada"  # séparer les lignes par |
    gst_number: str | None = None  # numéro TPS/TVH, une fois inscrit auprès de l'ARC
    business_timezone: str = "America/Winnipeg"  # fuseau des journées et des mois dans les rapports
    logo_path: str = "logo.png"  # chemin depuis le dossier backend ; absent = pas de logo

    @field_validator("database_url")
    @classmethod
    def use_asyncpg(cls, v: str) -> str:
        """Accepte l'adresse telle que Supabase la donne (postgresql://…) et choisit le bon pilote."""
        for prefix in ("postgresql://", "postgres://"):
            if v.startswith(prefix):
                return "postgresql+asyncpg://" + v[len(prefix):]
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
        return "pooler.supabase.com" in self.database_url or bool(os.environ.get("VERCEL"))

    @property
    def logo_file(self) -> Path:
        path = Path(self.logo_path)
        return path if path.is_absolute() else BACKEND_DIR / path


settings = Settings()
