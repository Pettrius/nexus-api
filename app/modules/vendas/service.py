from datetime import date, datetime, time, timedelta
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal

from fastapi import HTTPException, status
from sqlalchemy import Select, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.modules.financeiros.models import FinanceiroTitulo, FormaPagamento
from app.modules.pessoas.models import Pessoa
from app.modules.produtos.models import MovimentacaoEstoque, Produto
from app.modules.vendas.models import ItemVenda, Venda, VendaPagamento
from app.modules.vendas.schemas import VendaCreate, VendaUpdate


def query_vendas(
    cliente_id: int | None = None,
    status: str | None = None,
    busca: str | None = None,
    data_inicio: date | None = None,
    data_fim: date | None = None,
) -> Select:
    """Consulta das vendas, já filtrada — quem pagina é o chamador."""
    consulta = select(Venda).order_by(Venda.data_venda.desc())

    if cliente_id is not None:
        consulta = consulta.where(Venda.cliente_id == cliente_id)
    if status and status != "todos":
        consulta = consulta.where(Venda.status == status)
    if data_inicio:
        consulta = consulta.where(Venda.data_venda >= datetime.combine(data_inicio, time.min))
    if data_fim:
        consulta = consulta.where(Venda.data_venda <= datetime.combine(data_fim, time.max))

    if busca and busca.strip():
        termo = busca.strip()
        curinga = f"%{termo}%"
        clientes = select(Pessoa.id).where(Pessoa.nome.ilike(curinga))
        condicoes = [
            Venda.observacoes.ilike(curinga),
            Venda.status.ilike(curinga),
            Venda.cliente_id.in_(clientes),  # a tela busca pelo nome do cliente
        ]
        if termo.lstrip("#").isdigit():
            numero = int(termo.lstrip("#"))
            condicoes.append(Venda.numero_venda == numero)
            condicoes.append(Venda.id == numero)
        consulta = consulta.where(or_(*condicoes))

    return consulta


def list_vendas(
    db: Session,
    skip: int = 0,
    limit: int = 50,
    cliente_id: int | None = None,
    status: str | None = None,
    busca: str | None = None,
    data_inicio: date | None = None,
    data_fim: date | None = None,
) -> list[Venda]:
    consulta = query_vendas(cliente_id, status, busca, data_inicio, data_fim)
    return list(db.scalars(consulta.offset(skip).limit(limit)).all())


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


TENTATIVAS_NUMERO_VENDA = 5


def _proximo_numero_venda(db: Session) -> int:
    max_num = db.scalar(select(func.max(Venda.numero_venda)))
    return (max_num or 0) + 1


def _inserir_venda_com_numero(db: Session, venda: Venda) -> None:
    """Insere a venda resolvendo a disputa pelo número sequencial.

    MAX+1 devolve o mesmo número para duas vendas simultâneas. A coluna é
    única, então quem perde a corrida simplesmente tenta o número seguinte, em
    vez de estourar um erro de banco na cara do caixa.
    """
    for tentativa in range(TENTATIVAS_NUMERO_VENDA):
        venda.numero_venda = _proximo_numero_venda(db)
        savepoint = db.begin_nested()
        try:
            db.add(venda)
            db.flush()  # gera venda.id
        except IntegrityError:
            savepoint.rollback()
            venda.id = None  # o INSERT falhou: a venda volta a não existir
            if tentativa == TENTATIVAS_NUMERO_VENDA - 1:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Não foi possível gerar o número da venda. Tente novamente.",
                ) from None
        else:
            savepoint.commit()
            return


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
MILESIMO = Decimal("0.001")


def _centavos(valor: Decimal) -> Decimal:
    """Arredondamento comercial: meio centavo sobe (4,525 vira 4,53).

    É a regra de todo valor da venda — item, desconto e taxa — e a mesma que a
    tela usa. Antes o desconto seguia o arredondamento padrão do Python (meio
    centavo vai para o par: 4,525 virava 4,52) enquanto a tela mostrava 4,53, e
    item e taxa nem eram arredondados.
    """
    return valor.quantize(CENTAVO, rounding=ROUND_HALF_UP)


def _reais(valor: Decimal) -> str:
    """R$ 4.200,00 — para as mensagens de erro."""
    return "R$ " + f"{valor:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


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
        desconto = _centavos(valor or Decimal("0"))
        if desconto > subtotal:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"O desconto de R$ {desconto} é maior que o total dos itens "
                    f"(R$ {subtotal.quantize(CENTAVO)})."
                ),
            )
    else:
        desconto = _centavos(subtotal * _centavos(percentual or Decimal("0")) / 100)

    percentual_efetivo = _centavos(desconto / subtotal * 100)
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

    formas = _formas_por_id(db, pagamentos)
    for pag in pagamentos:
        forma = formas.get(pag.forma_pagamento_id)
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


def _montar_itens(itens_informados) -> tuple[list[ItemVenda], Decimal]:
    """Converte os itens recebidos em linhas de venda e devolve o subtotal."""
    linhas, subtotal_geral = [], Decimal("0")
    for item in itens_informados:
        # Mesma precisão das colunas: sem isto o subtotal usava 3,335 e o banco
        # gravava o preço como 3,34.
        quantidade = item.quantidade.quantize(MILESIMO, rounding=ROUND_HALF_UP)
        preco = _centavos(item.preco_unitario)
        subtotal = _centavos(quantidade * preco)
        subtotal_geral += subtotal
        linhas.append(ItemVenda(
            produto_id=item.produto_id,
            quantidade=quantidade,
            preco_unitario=preco,
            subtotal=subtotal,
        ))
    return linhas, subtotal_geral


def _formas_por_id(db: Session, pagamentos) -> dict[int, FormaPagamento]:
    """Carrega as formas de pagamento usadas, em uma consulta só."""
    ids = {pag.forma_pagamento_id for pag in pagamentos}
    if not ids:
        return {}
    return {
        forma.id: forma
        for forma in db.scalars(select(FormaPagamento).where(FormaPagamento.id.in_(ids))).all()
    }


def _montar_pagamentos(db: Session, pagamentos_informados) -> tuple[list[VendaPagamento], Decimal]:
    """Calcula a taxa de cada pagamento e devolve as linhas e o total de taxas.

    As formas de pagamento são carregadas de uma vez: antes era uma consulta por
    pagamento, dentro do laço.
    """
    if not pagamentos_informados:
        return [], Decimal("0")

    formas = _formas_por_id(db, pagamentos_informados)
    linhas, taxa_total = [], Decimal("0")
    for pag in pagamentos_informados:
        forma = formas.get(pag.forma_pagamento_id)
        valor = _centavos(pag.valor)
        # Arredondada por pagamento: a taxa total da venda é a soma das gravadas.
        taxa = _centavos(valor * forma.taxa_percentual / 100 + forma.taxa_fixa) if forma else Decimal("0")
        taxa_total += taxa
        linhas.append(VendaPagamento(
            forma_pagamento_id=pag.forma_pagamento_id,
            valor=valor,
            valor_taxa=taxa,
            valor_liquido=valor - taxa,
        ))
    return linhas, taxa_total


def _recalcular_totais(venda: Venda) -> None:
    """Refaz o desconto e os valores derivados a partir do estado da venda.

    Único lugar que decide os totais — criar e editar passam pelo mesmo caminho,
    então não há como os dois divergirem.
    """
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


def _validar_pagamentos_cobrem_o_total(venda: Venda, pagamentos) -> None:
    """Venda concluída tem de estar paga por inteiro, nem a mais nem a menos.

    Os títulos a receber saem dos pagamentos: uma venda de R$ 4.200 concluída
    com R$ 10 lançados era aceita, baixava o estoque, entrava inteira no
    faturamento e deixava só R$ 10 a receber. A única trava era a da tela.
    Troco não é pagamento: lança-se o que o cliente deve, não o que ele entregou.
    """
    pago = sum((p.valor for p in pagamentos), Decimal("0"))
    total = venda.valor_com_desconto
    if pago == total:
        return

    diferenca = total - pago
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=(
            f"Os pagamentos somam {_reais(pago)}, mas o total da venda é {_reais(total)} "
            f"({'faltam' if diferenca > 0 else 'sobram'} {_reais(abs(diferenca))}). "
            "Para concluir, a soma dos pagamentos precisa ser igual ao total."
        ),
    )


def _concluir_venda(db: Session, venda: Venda, itens, pagamentos, usuario_id: int | None) -> None:
    """Efeitos de concluir uma venda: baixa o estoque e gera o financeiro."""
    _validar_pagamentos_cobrem_o_total(venda, pagamentos)
    _baixar_estoque_venda(db, venda, itens, usuario_id)
    _gerar_titulos_financeiros_venda(db, venda, pagamentos)


def create_venda(db: Session, data: VendaCreate, usuario_id: int | None = None) -> Venda:
    """Cria venda com itens e pagamentos, calculando valores automaticamente."""
    itens_db, valor_sem_desconto = _montar_itens(data.itens)
    pagamentos_db, valor_taxa_total = _montar_pagamentos(db, data.pagamentos)

    venda = Venda(
        cliente_id=data.cliente_id,
        vendedor_id=data.vendedor_id,
        valor_sem_desconto=valor_sem_desconto,
        desconto_tipo=data.desconto_tipo,
        desconto_valor=data.desconto_valor,
        percentual_desconto=data.percentual_desconto,
        valor_taxa_pagamento=valor_taxa_total,
        status=data.status,
        observacoes=data.observacoes,
    )
    _recalcular_totais(venda)

    _inserir_venda_com_numero(db, venda)

    for linha in (*itens_db, *pagamentos_db):
        linha.venda_id = venda.id
        db.add(linha)

    # Processamento automático de Estoque e Financeiro se a venda for concluída
    if venda.status == "concluida":
        _concluir_venda(db, venda, itens_db, pagamentos_db, usuario_id)

    db.commit()
    db.refresh(venda)
    return venda


# O que já virou baixa de estoque e títulos a receber numa venda concluída.
CAMPOS_TRAVADOS_NA_VENDA_CONCLUIDA = (
    "itens", "pagamentos", "desconto_tipo", "desconto_valor", "percentual_desconto", "cliente_id",
)


def update_venda(db: Session, venda: Venda, data: VendaUpdate, usuario_id: int | None = None) -> Venda:
    old_status = venda.status

    if old_status == "concluida":
        # Trocar itens ou pagamentos aqui não refazia estoque nem títulos: a
        # tela nunca permitiu, mas a API aceitava e o financeiro ficava errado.
        travados = [c for c in CAMPOS_TRAVADOS_NA_VENDA_CONCLUIDA if getattr(data, c) is not None]
        if travados:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Venda concluída não pode ter itens, pagamentos, desconto ou cliente alterados: "
                    "o estoque e o financeiro já foram gerados a partir deles. "
                    "Cancele a venda e registre uma nova."
                ),
            )

    for campo in ("cliente_id", "vendedor_id", "desconto_tipo", "desconto_valor",
                  "percentual_desconto", "observacoes"):
        valor = getattr(data, campo)
        if valor is not None:
            setattr(venda, campo, valor)

    novos_itens_db: list[ItemVenda] | None = None
    if data.itens is not None:
        db.query(ItemVenda).filter(ItemVenda.venda_id == venda.id).delete()
        novos_itens_db, venda.valor_sem_desconto = _montar_itens(data.itens)
        for linha in novos_itens_db:
            linha.venda_id = venda.id
        db.add_all(novos_itens_db)

    novos_pagamentos_db: list[VendaPagamento] | None = None
    if data.pagamentos is not None:
        db.query(VendaPagamento).filter(VendaPagamento.venda_id == venda.id).delete()
        novos_pagamentos_db, venda.valor_taxa_pagamento = _montar_pagamentos(db, data.pagamentos)
        for linha in novos_pagamentos_db:
            linha.venda_id = venda.id
        db.add_all(novos_pagamentos_db)

    desconto_mudou = (
        data.percentual_desconto is not None
        or data.desconto_tipo is not None
        or data.desconto_valor is not None
    )
    if data.itens is not None or desconto_mudou or data.pagamentos is not None:
        _recalcular_totais(venda)

    if data.status is not None:
        venda.status = data.status
    new_status = venda.status

    if old_status != "concluida" and new_status == "concluida":
        _concluir_venda(
            db,
            venda,
            novos_itens_db if novos_itens_db is not None else get_itens_venda(db, venda.id),
            novos_pagamentos_db if novos_pagamentos_db is not None else get_pagamentos_venda(db, venda.id),
            usuario_id,
        )
    elif old_status == "concluida" and new_status == "cancelada":
        _estornar_estoque_venda(db, venda, usuario_id)
        _cancelar_titulos_financeiros_venda(db, venda.id)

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

