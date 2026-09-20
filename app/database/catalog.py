from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings

# Engine único e fixo do catálogo (banco central de controle)
engine = create_engine(settings.CATALOG_DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


class CatalogBase(DeclarativeBase):
    """Base dos models do catálogo."""


def get_catalog_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
