from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Lit les réglages dans le fichier .env (jamais dans le code)."""
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str
    secret_key: str = "change-moi"
    access_token_expire_minutes: int = 60

    # Informations imprimées sur les factures
    company_name: str = "Kamershoes Canada"
    company_address: str = "Winnipeg (Manitoba), Canada"  # séparer les lignes par |
    gst_number: str | None = None  # numéro TPS/TVH, une fois inscrit auprès de l'ARC
    business_timezone: str = "America/Winnipeg"  # fuseau des journées et des mois dans les rapports
    logo_path: str = "logo.png"  # chemin depuis le dossier backend ; absent = pas de logo


settings = Settings()
