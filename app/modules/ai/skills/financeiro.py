"""Skills do Agente de IA para análise financeira, fluxo de caixa e títulos."""
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.permissions import Permissao
from app.modules.ai.skills.base import skill
from app.modules.ai.skills.periodo import parametros_periodo, resolver_periodo
from app.modules.financeiros.models import CategoriaFinanceira, FinanceiroTitulo, FormaPagamento
from app.modules.pessoas.models import Pessoa

# Nenhum processo grava o status 'atrasado' automaticamente: um título vencido
# continua 'pendente'. "Vencido" é calculado (em aberto + vencimento passado),
# exatamente como a tela de Financeiro faz.
STATUS_EM_ABERTO = ("pendente", "atrasado")


def _filtro_vencidos():
    return (
        FinanceiroTitulo.status.in_(STATUS_EM_ABERTO),
        FinanceiroTitulo.data_vencimento < date.today(),
    )


@skill(
    name="consultar_titulos_financeiros",
    permissao=Permissao.FINANCEIRO_LER,
    description="Consulta contas a pagar (despesas) ou contas a receber (receitas), identificando títulos pendentes, quitados ou em atraso.",
    parameters={
        "type": "object",
        "properties": {
            "tipo": {
                "type": "string",
                "enum": ["receita", "despesa", "todos"],
                "description": "Tipo de título ('receita' para a receber, 'despesa' para a pagar)",
            },
            "status": {
                "type": "string",
                "enum": ["pendente", "vencido", "pago", "cancelado", "todos"],
                "description": "Status do título. 'pendente' = todos em aberto; 'vencido' = em aberto com vencimento já passado.",
            },
            "limite": {
                "type": "integer",
                "description": "Quantidade máxima de registros a retornar (padrão: 10)",
            },
        },
    },
)
def consultar_titulos_financeiros(
    db: Session,
    tipo: str = "todos",
    status: str = "pendente",
    limite: int = 10,
) -> dict:
    limite_ajustado = min(max(limite or 10, 1), 30)
    query = select(FinanceiroTitulo).order_by(FinanceiroTitulo.data_vencimento.asc())

    if tipo in ("receita", "despesa"):
        query = query.where(FinanceiroTitulo.tipo == tipo)
    if status in ("vencido", "atrasado"):
        query = query.where(*_filtro_vencidos())
    elif status == "pendente":
        query = query.where(FinanceiroTitulo.status.in_(STATUS_EM_ABERTO))
    elif status in ("pago", "cancelado"):
        query = query.where(FinanceiroTitulo.status == status)

    titulos = list(db.scalars(query.limit(limite_ajustado)).all())

    hoje = date.today()
    resultado = []
    for t in titulos:
        pessoa = db.get(Pessoa, t.pessoa_id) if t.pessoa_id else None
        cat = db.get(CategoriaFinanceira, t.categoria_id) if t.categoria_id else None
        forma = db.get(FormaPagamento, t.forma_pagamento_id) if t.forma_pagamento_id else None

        dias_diferenca = (t.data_vencimento - hoje).days if t.data_vencimento else 0
        em_atraso = t.status in STATUS_EM_ABERTO and dias_diferenca < 0

        resultado.append({
            "id": t.id,
            "tipo": t.tipo,
            "descricao": t.descricao or "Sem descrição",
            "valor": float(t.valor),
            "data_vencimento": t.data_vencimento.strftime("%d/%m/%Y") if t.data_vencimento else None,
            "data_pagamento": t.data_pagamento.strftime("%d/%m/%Y") if t.data_pagamento else None,
            "status": t.status,
            "vencido": em_atraso,
            "dias_para_vencer_ou_atraso": dias_diferenca,
            "pessoa_nome": pessoa.nome if pessoa else None,
            "pessoa_telefone": pessoa.telefone if pessoa else None,
            "categoria": cat.nome if cat else None,
            "forma_pagamento": forma.nome if forma else None,
        })

    return {
        "total_encontrados": len(resultado),
        "titulos": resultado,
    }


@skill(
    name="obter_kpis_financeiros",
    permissao=Permissao.FINANCEIRO_LER,
    description=(
        "Balanço financeiro da empresa: total a receber e a pagar em aberto, saldo previsto e títulos vencidos. "
        "O período informado recorta o que já foi liquidado (recebido e pago); o que está em aberto é sempre a posição atual."
    ),
    parameters={
        "type": "object",
        "properties": parametros_periodo("Recorta o realizado pela data de pagamento."),
    },
)
def obter_kpis_financeiros(
    db: Session,
    periodo: str | None = None,
    data_inicio: str | None = None,
    data_fim: str | None = None,
) -> dict:
    try:
        janela = resolver_periodo(periodo, data_inicio, data_fim, padrao="tudo")
    except ValueError as erro:
        return {"erro": str(erro)}

    receitas_pendentes = db.scalar(
        select(func.sum(FinanceiroTitulo.valor)).where(
            FinanceiroTitulo.tipo == "receita",
            FinanceiroTitulo.status.in_(STATUS_EM_ABERTO),
        )
    ) or Decimal("0")

    despesas_pendentes = db.scalar(
        select(func.sum(FinanceiroTitulo.valor)).where(
            FinanceiroTitulo.tipo == "despesa",
            FinanceiroTitulo.status.in_(STATUS_EM_ABERTO),
        )
    ) or Decimal("0")

    filtros_liquidacao = janela.filtros(FinanceiroTitulo.data_pagamento)

    receitas_pagas = db.scalar(
        select(func.sum(FinanceiroTitulo.valor)).where(
            FinanceiroTitulo.tipo == "receita", FinanceiroTitulo.status == "pago", *filtros_liquidacao
        )
    ) or Decimal("0")

    despesas_pagas = db.scalar(
        select(func.sum(FinanceiroTitulo.valor)).where(
            FinanceiroTitulo.tipo == "despesa", FinanceiroTitulo.status == "pago", *filtros_liquidacao
        )
    ) or Decimal("0")

    total_titulos_vencidos = db.scalar(
        select(func.count(FinanceiroTitulo.id)).where(*_filtro_vencidos())
    ) or 0

    saldo_realizado = receitas_pagas - despesas_pagas
    # Projeção olha só o que está em aberto: somar o realizado do período
    # misturaria recortes diferentes no mesmo número.
    saldo_projetado = receitas_pendentes - despesas_pendentes

    return {
        "periodo_do_realizado": janela.rotulo,
        "contas_a_receber_pendentes": float(receitas_pendentes),
        "contas_a_pagar_pendentes": float(despesas_pendentes),
        "total_receitas_liquidadas": float(receitas_pagas),
        "total_despesas_liquidadas": float(despesas_pagas),
        "saldo_realizado_no_periodo": float(saldo_realizado),
        "saldo_projetado_das_pendencias": float(saldo_projetado),
        "quantidade_titulos_vencidos": total_titulos_vencidos,
    }
