from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.config import settings


def _engine_options() -> dict:
    """
    En local : un pool de connexions classique.
    En ligne (Vercel + pooler Supabase) : chaque requête ouvre et rend sa connexion (NullPool),
    et les requêtes préparées reçoivent un nom unique, car le pooler en mode « transaction »
    peut faire passer deux requêtes successives par deux connexions différentes.
    """
    if not settings.use_db_pooler:
        return {}
    return {
        "poolclass": NullPool,
        "connect_args": {
            "statement_cache_size": 0,
            "prepared_statement_cache_size": 0,
            "prepared_statement_name_func": lambda: f"__asyncpg_{uuid4()}__",
        },
    }


engine = create_async_engine(settings.database_url, echo=False, **_engine_options())
SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def get_session():
    """Dépendance FastAPI : une session par requête."""
    async with SessionLocal() as session:
        yield session
