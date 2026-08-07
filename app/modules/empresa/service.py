from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.empresa.models import Empresa
from app.modules.empresa.schemas import EmpresaCreate, EmpresaUpdate


def get_empresa(db: Session) -> Empresa | None:
    """Retorna o registro da empresa (espera-se apenas um por tenant)."""
    return db.scalar(select(Empresa).limit(1))


def get_empresa_by_id(db: Session, empresa_id: int) -> Empresa | None:
    return db.get(Empresa, empresa_id)


def create_empresa(db: Session, data: EmpresaCreate) -> Empresa:
    empresa = Empresa(**data.model_dump())
    db.add(empresa)
    db.commit()
    db.refresh(empresa)
    return empresa


def update_empresa(db: Session, empresa: Empresa, data: EmpresaUpdate) -> Empresa:
    for campo, valor in data.model_dump(exclude_unset=True).items():
        setattr(empresa, campo, valor)
    db.commit()
    db.refresh(empresa)
    return empresa


def delete_empresa(db: Session, empresa: Empresa) -> None:
    db.delete(empresa)
    db.commit()
