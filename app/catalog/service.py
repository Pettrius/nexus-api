from sqlalchemy import select
from sqlalchemy.orm import Session

from app.catalog.models import Tenant


def get_tenant_by_id(db: Session, tenant_id: int) -> Tenant | None:
    return db.get(Tenant, tenant_id)


def get_tenant_by_identificador(db: Session, identificador: str) -> Tenant | None:
    # Usado no login: traduz o código digitado pelo cliente (ex.: "1001")
    return db.scalar(select(Tenant).where(Tenant.identificador == identificador))