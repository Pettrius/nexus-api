from datetime import datetime, timedelta
from decimal import ROUND_DOWN, Decimal

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.financeiros.models import FinanceiroTitulo, FormaPagamento
from app.modules.produtos.models import MovimentacaoEstoque, Produto
from app.modules.vendas.models import ItemVenda, Venda, VendaPagamento
from app.modules.vendas.schemas import VendaCreate, VendaUpdate


def list_vendas(
    db: Session,
    skip: int = 0,
    limit: int = 50,
    cliente_id: int | None = None,
    status: str | None = None,
) -> list[Venda]:
    query = select(Venda).order_by(Venda.data_venda.desc())
    if cliente_id is not None:
        query = query.where(Venda.cliente_id == cliente_id)
    if status and status != "todos":
        query = query.where(Venda.status == status)
    return list(db.scalars(query.offset(skip).limit(limit)).all())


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


def _quantidade(valor) -> str:
    """Formata quantidade sem zeros à toa: 5.000 vira "5", 2.500 vira "2.5"."""
    texto = f"{valor:f}"
    if "." in texto:
        texto = texto.rstrip("0").rstrip(".")
    return texto or "0"


def _carregar_produtos_travados(db: Session, produto_ids: list[int]) -> dict[int, Produto]:
    """Carrega os produtos bloqueando as linhas até o fim da transação.

    Sem a trava, duas vendas simultâneas do mesmo produto leem o mesmo saldo,
    ambas passam na validação e o estoque fica negativo. (No SQLite dos testes o
    FOR UPDATE é ignorado; a validação continua valendo.)
    """
    if not produto_ids:
        return {}
    produtos = db.scalars(
        select(Produto).where(Produto.id.in_(produto_ids)).with_for_update()
    ).all()
    return {p.id: p for p in produtos}


def _validar_estoque_disponivel(db: Session, itens: list[ItemVenda]) -> dict[int, Produto]:
    """Confere o saldo antes de baixar, e devolve os produtos já travados.

    A regra existia apenas na tela de vendas: uma chamada direta à API deixava o
    saldo negativo. Valida tudo antes de alterar qualquer coisa, para a venda não
    ser aplicada pela metade e o erro citar todos os problemas de uma vez.
    """
    necessario: dict[int, Decimal] = {}
    for item in itens:
        necessario[item.produto_id] = necessario.get(item.produto_id, Decimal("0")) + item.quantidade

    produtos = _carregar_produtos_travados(db, list(necessario))

    faltantes = []
    for produto_id, quantidade in necessario.items():
        produto = produtos.get(produto_id)
        if produto is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Produto #{produto_id} não encontrado no catálogo.",
            )
        if produto.saldo_atual < quantidade:
            faltantes.append(
                f"'{produto.nome}' (pedido: {_quantidade(quantidade)}, "
                f"disponível: {_quantidade(produto.saldo_atual)})"
            )

    if faltantes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Estoque insuficiente para concluir a venda: " + "; ".join(faltantes) + ".",
        )
    return produtos


def _baixar_estoque_venda(db: Session, venda: Venda, itens: list[ItemVenda], usuario_id: int | None = None) -> None:
    produtos = _validar_estoque_disponivel(db, itens)
    for item in itens:
        produto = produtos.get(item.produto_id)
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


CENTAVO = Decimal("0.01")


def _calcular_desconto(
    subtotal: Decimal,
    tipo: str,
    percentual: Decimal,
    valor: Decimal,
) -> tuple[Decimal, Decimal]:
    """Resolve o desconto da venda e devolve (valor do desconto, percentual efetivo).

    O operador informa em % ou em reais. Em reais, o valor digitado é respeitado
    ao centavo e o percentual guardado passa a ser apenas o derivado, para
    relatórios e telas continuarem com uma referência única.
    """
    if subtotal <= 0:
        return Decimal("0"), Decimal("0")

    if tipo == "valor":
        desconto = (valor or Decimal("0")).quantize(CENTAVO)
        if desconto > subtotal:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"O desconto de R$ {desconto} é maior que o total dos itens "
                    f"(R$ {subtotal.quantize(CENTAVO)})."
                ),
            )
    else:
        desconto = (subtotal * (percentual or Decimal("0")) / 100).quantize(CENTAVO)

    percentual_efetivo = (desconto / subtotal * 100).quantize(CENTAVO)
    return desconto, percentual_efetivo


def _dividir_em_parcelas(total: Decimal, parcelas: int) -> list[Decimal]:
    """Divide um valor em parcelas de centavos exatos.

    A sobra do arredondamento vai na primeira parcela, como fazem as operadoras:
    R$ 100,00 em 3x = 33,34 + 33,33 + 33,33.
    """
    if parcelas <= 1:
        return [total]
    base = (total / parcelas).quantize(Decimal("0.01"), rounding=ROUND_DOWN)
    valores = [base] * parcelas
    valores[0] += total - (base * parcelas)
    return valores


def _gerar_titulos_financeiros_venda(db: Session, venda: Venda, pagamentos: list[VendaPagamento]) -> None:
    """Gera um título por parcela de cada pagamento da venda.

    Títulos anteriores desta venda que ainda não foram liquidados são descartados
    antes de gerar os novos — antes a busca por título equivalente fazia dois
    pagamentos de mesmo valor e forma colapsarem em um só, sumindo com dinheiro.
    """
    data_base = (venda.data_venda or datetime.now()).date()

    db.query(FinanceiroTitulo).filter(
        FinanceiroTitulo.venda_id == venda.id,
        FinanceiroTitulo.status != "pago",
    ).delete(synchronize_session=False)

    for pag in pagamentos:
        forma = db.get(FormaPagamento, pag.forma_pagamento_id)
        dias_primeira = forma.dias_recebimento if forma else 0
        parcelas = max(1, forma.numero_parcelas if forma else 1)
        intervalo = max(1, forma.intervalo_dias if forma else 30)

        for indice, valor_parcela in enumerate(_dividir_em_parcelas(pag.valor_liquido, parcelas)):
            data_vencimento = data_base + timedelta(days=dias_primeira + indice * intervalo)
            # À vista (sem prazo) já nasce liquidado; as demais parcelas ficam pendentes.
            liquidado = dias_primeira == 0 and indice == 0
            sufixo = f" ({indice + 1}/{parcelas})" if parcelas > 1 else ""

            db.add(FinanceiroTitulo(
                tipo="receita",
                descricao=f"Recebimento Venda #{venda.numero_venda}{sufixo}",
                valor=valor_parcela,
                data_vencimento=data_vencimento,
                data_pagamento=data_vencimento if liquidado else None,
                status="pago" if liquidado else "pendente",
                forma_pagamento_id=pag.forma_pagamento_id,
                pessoa_id=venda.cliente_id,
                venda_id=venda.id,
                observacoes=venda.observacoes,
            ))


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

    # Aplicar desconto (percentual ou em reais)
    valor_desconto, percentual_efetivo = _calcular_desconto(
        valor_sem_desconto, data.desconto_tipo, data.percentual_desconto, data.desconto_valor
    )
    valor_com_desconto = valor_sem_desconto - valor_desconto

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
        desconto_tipo=data.desconto_tipo,
        desconto_valor=valor_desconto if data.desconto_tipo == "valor" else Decimal("0"),
        percentual_desconto=percentual_efetivo,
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
    if data.desconto_tipo is not None:
        venda.desconto_tipo = data.desconto_tipo
    if data.desconto_valor is not None:
        venda.desconto_valor = data.desconto_valor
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

    desconto_mudou = (
        data.percentual_desconto is not None
        or data.desconto_tipo is not None
        or data.desconto_valor is not None
    )
    if data.itens is not None or desconto_mudou or data.pagamentos is not None:
        valor_desconto, percentual_efetivo = _calcular_desconto(
            venda.valor_sem_desconto,
            venda.desconto_tipo,
            venda.percentual_desconto,
            venda.desconto_valor,
        )
        venda.desconto_valor = valor_desconto if venda.desconto_tipo == "valor" else Decimal("0")
        venda.percentual_desconto = percentual_efetivo
        venda.valor_com_desconto = venda.valor_sem_desconto - valor_desconto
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

