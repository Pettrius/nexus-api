from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.financeiros.models import FinanceiroTitulo, FormaPagamento
from app.modules.produtos.models import MovimentacaoEstoque, Produto
from app.modules.vendas.models import ItemVenda, Venda, VendaPagamento
from app.modules.vendas.schemas import VendaCreate, VendaUpdate


def list_vendas(db: Session, skip: int = 0, limit: int = 50) -> list[Venda]:
    return list(db.scalars(
        select(Venda).order_by(Venda.data_venda.desc()).offset(skip).limit(limit)
    ).all())


def get_venda(db: Session, venda_id: int) -> Venda | None:
    return db.get(Venda, venda_id)


def get_itens_venda(db: Session, venda_id: int) -> list[ItemVenda]:
    return list(db.scalars(
        select(ItemVenda).where(ItemVenda.venda_id == venda_id)
    ).all())


def get_pagamentos_venda(db: Session, venda_id: int) -> list[VendaPagamento]:
    return list(db.scalars(
        select(VendaPagamento).where(VendaPagamento.venda_id == venda_id)
    ).all())


def _proximo_numero_venda(db: Session) -> int:
    max_num = db.scalar(select(func.max(Venda.numero_venda)))
    return (max_num or 0) + 1


def _baixar_estoque_venda(db: Session, venda: Venda, itens: list[ItemVenda], usuario_id: int | None = None) -> None:
    for item in itens:
        produto = db.get(Produto, item.produto_id)
        if produto is not None:
            produto.saldo_atual -= item.quantidade
            mov = MovimentacaoEstoque(
                produto_id=item.produto_id,
                usuario_id=usuario_id,
                tipo_movimentacao="saida",
                quantidade=item.quantidade,
                preco_unitario=item.preco_unitario,
                motivo=f"Venda #{venda.numero_venda}",
                referencia_tipo="venda",
                referencia_id=venda.id,
            )
            db.add(mov)


def _estornar_estoque_venda(db: Session, venda: Venda, usuario_id: int | None = None) -> None:
    itens = get_itens_venda(db, venda.id)
    for item in itens:
        produto = db.get(Produto, item.produto_id)
        if produto is not None:
            produto.saldo_atual += item.quantidade
            mov = MovimentacaoEstoque(
                produto_id=item.produto_id,
                usuario_id=usuario_id,
                tipo_movimentacao="entrada",
                quantidade=item.quantidade,
                preco_unitario=item.preco_unitario,
                motivo=f"Estorno por cancelamento da Venda #{venda.numero_venda}",
                referencia_tipo="venda",
                referencia_id=venda.id,
            )
            db.add(mov)


def _gerar_titulos_financeiros_venda(db: Session, venda: Venda, pagamentos: list[VendaPagamento]) -> None:
    data_base = (venda.data_venda or datetime.now()).date()
    for pag in pagamentos:
        forma = db.get(FormaPagamento, pag.forma_pagamento_id)
        dias = forma.dias_recebimento if forma else 0
        data_vencimento = data_base + timedelta(days=dias)

        titulo_existente = db.scalar(
            select(FinanceiroTitulo).where(
                FinanceiroTitulo.venda_id == venda.id,
                FinanceiroTitulo.forma_pagamento_id == pag.forma_pagamento_id,
                FinanceiroTitulo.valor == pag.valor_liquido,
            )
        )
        if titulo_existente:
            titulo_existente.status = "pago" if dias == 0 else "pendente"
        else:
            titulo = FinanceiroTitulo(
                tipo="receita",
                descricao=f"Recebimento Venda #{venda.numero_venda}",
                valor=pag.valor_liquido,
                data_vencimento=data_vencimento,
                data_pagamento=data_vencimento if dias == 0 else None,
                status="pago" if dias == 0 else "pendente",
                forma_pagamento_id=pag.forma_pagamento_id,
                pessoa_id=venda.cliente_id,
                venda_id=venda.id,
                observacoes=venda.observacoes,
            )
            db.add(titulo)


def _cancelar_titulos_financeiros_venda(db: Session, venda_id: int) -> None:
    titulos = list(db.scalars(
        select(FinanceiroTitulo).where(FinanceiroTitulo.venda_id == venda_id)
    ).all())
    for t in titulos:
        t.status = "cancelado"


def create_venda(db: Session, data: VendaCreate, usuario_id: int | None = None) -> Venda:
    """Cria venda com itens e pagamentos, calculando valores automaticamente."""
    # Calcular totais dos itens
    valor_sem_desconto = Decimal("0")
    itens_db = []
    for item in data.itens:
        subtotal = item.quantidade * item.preco_unitario
        valor_sem_desconto += subtotal
        itens_db.append(ItemVenda(
            produto_id=item.produto_id,
            quantidade=item.quantidade,
            preco_unitario=item.preco_unitario,
            subtotal=subtotal,
        ))

    # Aplicar desconto
    valor_com_desconto = valor_sem_desconto * (1 - data.percentual_desconto / 100)

    # Calcular taxas dos pagamentos
    valor_taxa_total = Decimal("0")
    pagamentos_db = []
    for pag in data.pagamentos:
        forma = db.get(FormaPagamento, pag.forma_pagamento_id)
        taxa = Decimal("0")
        if forma:
            taxa = (pag.valor * forma.taxa_percentual / 100) + forma.taxa_fixa
        valor_liquido_pag = pag.valor - taxa
        valor_taxa_total += taxa
        pagamentos_db.append(VendaPagamento(
            forma_pagamento_id=pag.forma_pagamento_id,
            valor=pag.valor,
            valor_taxa=taxa,
            valor_liquido=valor_liquido_pag,
        ))

    valor_liquido = valor_com_desconto - valor_taxa_total

    venda = Venda(
        numero_venda=_proximo_numero_venda(db),
        cliente_id=data.cliente_id,
        vendedor_id=data.vendedor_id,
        valor_sem_desconto=valor_sem_desconto,
        percentual_desconto=data.percentual_desconto,
        valor_com_desconto=valor_com_desconto,
        valor_taxa_pagamento=valor_taxa_total,
        valor_liquido=valor_liquido,
        status=data.status,
        observacoes=data.observacoes,
    )
    db.add(venda)
    db.flush()  # gera venda.id

    for item in itens_db:
        item.venda_id = venda.id
        db.add(item)

    for pag in pagamentos_db:
        pag.venda_id = venda.id
        db.add(pag)

    # Processamento automático de Estoque e Financeiro se a venda for concluída
    if venda.status == "concluida":
        _baixar_estoque_venda(db, venda, itens_db, usuario_id)
        _gerar_titulos_financeiros_venda(db, venda, pagamentos_db)

    db.commit()
    db.refresh(venda)
    return venda


def update_venda(db: Session, venda: Venda, data: VendaUpdate, usuario_id: int | None = None) -> Venda:
    old_status = venda.status

    if data.cliente_id is not None:
        venda.cliente_id = data.cliente_id
    if data.vendedor_id is not None:
        venda.vendedor_id = data.vendedor_id
    if data.percentual_desconto is not None:
        venda.percentual_desconto = data.percentual_desconto
    if data.observacoes is not None:
        venda.observacoes = data.observacoes

    novos_itens_db: list[ItemVenda] | None = None
    if data.itens is not None:
        db.query(ItemVenda).filter(ItemVenda.venda_id == venda.id).delete()
        valor_sem_desconto = Decimal("0")
        novos_itens_db = []
        for item in data.itens:
            subtotal = item.quantidade * item.preco_unitario
            valor_sem_desconto += subtotal
            novos_itens_db.append(ItemVenda(
                venda_id=venda.id,
                produto_id=item.produto_id,
                quantidade=item.quantidade,
                preco_unitario=item.preco_unitario,
                subtotal=subtotal,
            ))
        db.add_all(novos_itens_db)
        venda.valor_sem_desconto = valor_sem_desconto

    novos_pagamentos_db: list[VendaPagamento] | None = None
    if data.pagamentos is not None:
        db.query(VendaPagamento).filter(VendaPagamento.venda_id == venda.id).delete()
        valor_taxa_total = Decimal("0")
        novos_pagamentos_db = []
        for pag in data.pagamentos:
            forma = db.get(FormaPagamento, pag.forma_pagamento_id)
            taxa = Decimal("0")
            if forma:
                taxa = (pag.valor * forma.taxa_percentual / 100) + forma.taxa_fixa
            valor_liquido_pag = pag.valor - taxa
            valor_taxa_total += taxa
            novos_pagamentos_db.append(VendaPagamento(
                venda_id=venda.id,
                forma_pagamento_id=pag.forma_pagamento_id,
                valor=pag.valor,
                valor_taxa=taxa,
                valor_liquido=valor_liquido_pag,
            ))
        db.add_all(novos_pagamentos_db)
        venda.valor_taxa_pagamento = valor_taxa_total

    if data.itens is not None or data.percentual_desconto is not None or data.pagamentos is not None:
        venda.valor_com_desconto = venda.valor_sem_desconto * (1 - (venda.percentual_desconto or Decimal("0")) / 100)
        venda.valor_liquido = venda.valor_com_desconto - (venda.valor_taxa_pagamento or Decimal("0"))

    if data.status is not None:
        venda.status = data.status
    new_status = venda.status

    if old_status != "concluida" and new_status == "concluida":
        itens_para_baixar = novos_itens_db if novos_itens_db is not None else get_itens_venda(db, venda.id)
        _baixar_estoque_venda(db, venda, itens_para_baixar, usuario_id)
        pagamentos_para_titulos = novos_pagamentos_db if novos_pagamentos_db is not None else get_pagamentos_venda(db, venda.id)
        _gerar_titulos_financeiros_venda(db, venda, pagamentos_para_titulos)
    elif old_status == "concluida" and new_status == "cancelada":
        _estornar_estoque_venda(db, venda, usuario_id)
        _cancelar_titulos_financeiros_venda(db, venda.id)
    elif old_status == "cancelada" and new_status == "concluida":
        itens_para_baixar = novos_itens_db if novos_itens_db is not None else get_itens_venda(db, venda.id)
        _baixar_estoque_venda(db, venda, itens_para_baixar, usuario_id)
        pagamentos_para_titulos = novos_pagamentos_db if novos_pagamentos_db is not None else get_pagamentos_venda(db, venda.id)
        _gerar_titulos_financeiros_venda(db, venda, pagamentos_para_titulos)

    db.commit()
    db.refresh(venda)
    return venda


def delete_venda(db: Session, venda: Venda, usuario_id: int | None = None) -> None:
    if venda.status == "concluida":
        _estornar_estoque_venda(db, venda, usuario_id)
        _cancelar_titulos_financeiros_venda(db, venda.id)

    # Remove itens e pagamentos associados
    db.query(ItemVenda).filter(ItemVenda.venda_id == venda.id).delete()
    db.query(VendaPagamento).filter(VendaPagamento.venda_id == venda.id).delete()
    db.delete(venda)
    db.commit()

