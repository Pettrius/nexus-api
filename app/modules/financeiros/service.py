from datetime import date
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.modules.financeiros.models import CategoriaFinanceira, FinanceiroTitulo, FormaPagamento
from app.modules.financeiros.schemas import (
    CategoriaCreate, CategoriaUpdate,
    FormaPagamentoCreate, FormaPagamentoUpdate,
    TituloCreate, TituloUpdate,
)


# ── FormaPagamento ───────────────────────────────────────────────────────────

def list_formas_pagamento(db: Session) -> list[FormaPagamento]:
    return list(db.scalars(select(FormaPagamento)).all())


def get_forma_pagamento(db: Session, fp_id: int) -> FormaPagamento | None:
    return db.get(FormaPagamento, fp_id)


def create_forma_pagamento(db: Session, data: FormaPagamentoCreate) -> FormaPagamento:
    fp = FormaPagamento(**data.model_dump())
    db.add(fp)
    db.commit()
    db.refresh(fp)
    return fp


def update_forma_pagamento(db: Session, fp: FormaPagamento, data: FormaPagamentoUpdate) -> FormaPagamento:
    for campo, valor in data.model_dump(exclude_unset=True).items():
        setattr(fp, campo, valor)
    db.commit()
    db.refresh(fp)
    return fp


def delete_forma_pagamento(db: Session, fp: FormaPagamento) -> None:
    db.delete(fp)
    db.commit()


# ── CategoriaFinanceira ─────────────────────────────────────────────────────

def list_categorias(db: Session) -> list[CategoriaFinanceira]:
    return list(db.scalars(select(CategoriaFinanceira)).all())


def get_categoria(db: Session, cat_id: int) -> CategoriaFinanceira | None:
    return db.get(CategoriaFinanceira, cat_id)


def create_categoria(db: Session, data: CategoriaCreate) -> CategoriaFinanceira:
    cat = CategoriaFinanceira(**data.model_dump())
    db.add(cat)
    db.commit()
    db.refresh(cat)
    return cat


def update_categoria(db: Session, cat: CategoriaFinanceira, data: CategoriaUpdate) -> CategoriaFinanceira:
    for campo, valor in data.model_dump(exclude_unset=True).items():
        setattr(cat, campo, valor)
    db.commit()
    db.refresh(cat)
    return cat


def delete_categoria(db: Session, cat: CategoriaFinanceira) -> None:
    db.delete(cat)
    db.commit()


# ── FinanceiroTitulo ─────────────────────────────────────────────────────────

def list_titulos(
    db: Session,
    tipo: str | None = None,
    status: str | None = None,
    pessoa_id: int | None = None,
    categoria_id: int | None = None,
    data_inicio: date | None = None,
    data_fim: date | None = None,
    busca: str | None = None,
    ordem: str = "vencimento_desc",
    skip: int = 0,
    limit: int = 200,
) -> list[FinanceiroTitulo]:
    query = select(FinanceiroTitulo)

    if tipo and tipo != "todos":
        query = query.where(FinanceiroTitulo.tipo == tipo)
    if status and status != "todos":
        query = query.where(FinanceiroTitulo.status == status)
    if pessoa_id:
        query = query.where(FinanceiroTitulo.pessoa_id == pessoa_id)
    if categoria_id:
        query = query.where(FinanceiroTitulo.categoria_id == categoria_id)
    if data_inicio:
        query = query.where(FinanceiroTitulo.data_vencimento >= data_inicio)
    if data_fim:
        query = query.where(FinanceiroTitulo.data_vencimento <= data_fim)
    if busca and busca.strip():
        termo = f"%{busca.strip()}%"
        query = query.where(
            or_(
                FinanceiroTitulo.descricao.ilike(termo),
                FinanceiroTitulo.observacoes.ilike(termo),
            )
        )

    if ordem == "vencimento_asc":
        query = query.order_by(FinanceiroTitulo.data_vencimento.asc())
    elif ordem == "id_desc":
        query = query.order_by(FinanceiroTitulo.id.desc())
    else:  # default: vencimento_desc
        query = query.order_by(FinanceiroTitulo.data_vencimento.desc())

    return list(db.scalars(query.offset(skip).limit(limit)).all())


def get_titulo(db: Session, titulo_id: int) -> FinanceiroTitulo | None:
    return db.get(FinanceiroTitulo, titulo_id)


def create_titulo(db: Session, data: TituloCreate) -> FinanceiroTitulo:
    titulo = FinanceiroTitulo(**data.model_dump())
    db.add(titulo)
    db.commit()
    db.refresh(titulo)
    return titulo


def update_titulo(db: Session, titulo: FinanceiroTitulo, data: TituloUpdate) -> FinanceiroTitulo:
    for campo, valor in data.model_dump(exclude_unset=True).items():
        setattr(titulo, campo, valor)
    db.commit()
    db.refresh(titulo)
    return titulo


def delete_titulo(db: Session, titulo: FinanceiroTitulo) -> None:
    db.delete(titulo)
    db.commit()
