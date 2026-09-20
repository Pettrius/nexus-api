from datetime import date
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.financeiros.models import CategoriaFinanceira, FinanceiroTitulo, FormaPagamento
from app.modules.financeiros.schemas import (
    CategoriaCreate,
    CategoriaUpdate,
    FormaPagamentoCreate,
    FormaPagamentoUpdate,
    TituloCreate,
    TituloUpdate,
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


def _erro_em_uso(db: Session, o_que: str, onde: str) -> HTTPException:
    db.rollback()
    return HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=(
            f"Não é possível excluir: {o_que} já está em uso em {onde}. "
            "Para parar de usá-la, crie uma nova e deixe esta apenas de histórico."
        ),
    )


def delete_forma_pagamento(db: Session, fp: FormaPagamento) -> None:
    try:
        db.delete(fp)
        db.commit()
    except IntegrityError as exc:
        raise _erro_em_uso(db, "esta forma de pagamento", "vendas ou lançamentos financeiros") from exc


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
    try:
        db.delete(cat)
        db.commit()
    except IntegrityError as exc:
        raise _erro_em_uso(db, "esta categoria", "lançamentos financeiros") from exc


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


# Campos que a venda recalcula: mexer neles pelo financeiro seria desfeito na
# próxima edição da venda, e a conferência caixa x venda deixaria de fechar.
CAMPOS_DEFINIDOS_PELA_VENDA = ("valor", "data_vencimento", "forma_pagamento_id")

MSG_TITULO_DE_VENDA = (
    "Este título foi gerado por uma venda. Valor, vencimento e forma de pagamento "
    "são alterados na própria venda."
)


def _validar_categoria(db: Session, categoria_id: int | None, tipo: str) -> None:
    """Uma categoria de despesa em um título de receita bagunça todo o relatório."""
    if categoria_id is None:
        return
    categoria = db.get(CategoriaFinanceira, categoria_id)
    if categoria is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Categoria financeira não encontrada.",
        )
    if categoria.tipo != tipo:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"A categoria '{categoria.nome}' é de {categoria.tipo} e não pode ser "
                f"usada em um título de {tipo}."
            ),
        )


def create_titulo(db: Session, data: TituloCreate) -> FinanceiroTitulo:
    _validar_categoria(db, data.categoria_id, data.tipo)
    titulo = FinanceiroTitulo(**data.model_dump())
    db.add(titulo)
    db.commit()
    db.refresh(titulo)
    return titulo


def update_titulo(db: Session, titulo: FinanceiroTitulo, data: TituloUpdate) -> FinanceiroTitulo:
    campos = data.model_dump(exclude_unset=True)

    if titulo.venda_id is not None:
        travados = [
            campo for campo in CAMPOS_DEFINIDOS_PELA_VENDA
            if campo in campos and campos[campo] != getattr(titulo, campo)
        ]
        if travados:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=MSG_TITULO_DE_VENDA)

    if "categoria_id" in campos:
        _validar_categoria(db, campos["categoria_id"], titulo.tipo)

    for campo, valor in campos.items():
        setattr(titulo, campo, valor)
    db.commit()
    db.refresh(titulo)
    return titulo


def delete_titulo(db: Session, titulo: FinanceiroTitulo) -> None:
    if titulo.venda_id is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Este título foi gerado por uma venda e não pode ser excluído pelo financeiro. "
                "Cancele ou edite a venda correspondente."
            ),
        )
    db.delete(titulo)
    db.commit()


def resumo_financeiro(db: Session) -> dict:
    """Calcula os KPIs no banco, considerando todos os títulos do tenant."""
    hoje = date.today()

    def _soma(tipo: str, status: str, vencidos: bool = False) -> Decimal:
        filtros = [FinanceiroTitulo.tipo == tipo, FinanceiroTitulo.status == status]
        if vencidos:
            filtros.append(FinanceiroTitulo.data_vencimento < hoje)
        return db.scalar(select(func.sum(FinanceiroTitulo.valor)).where(*filtros)) or Decimal("0")

    def _conta(tipo: str, status: str, vencidos: bool = False) -> int:
        filtros = [FinanceiroTitulo.tipo == tipo, FinanceiroTitulo.status == status]
        if vencidos:
            filtros.append(FinanceiroTitulo.data_vencimento < hoje)
        return db.scalar(select(func.count(FinanceiroTitulo.id)).where(*filtros)) or 0

    a_receber = _soma("receita", "pendente")
    a_pagar = _soma("despesa", "pendente")
    recebido = _soma("receita", "pago")
    pago = _soma("despesa", "pago")
    vencido_receber = _soma("receita", "pendente", vencidos=True)
    vencido_pagar = _soma("despesa", "pendente", vencidos=True)

    return {
        "total_a_receber": a_receber,
        "quantidade_a_receber": _conta("receita", "pendente"),
        "total_a_pagar": a_pagar,
        "quantidade_a_pagar": _conta("despesa", "pendente"),
        "saldo_previsto": a_receber - a_pagar,
        "total_recebido": recebido,
        "total_pago": pago,
        "saldo_realizado": recebido - pago,
        "total_vencido_a_receber": vencido_receber,
        "total_vencido_a_pagar": vencido_pagar,
        "quantidade_vencidos": _conta("receita", "pendente", vencidos=True)
        + _conta("despesa", "pendente", vencidos=True),
    }
