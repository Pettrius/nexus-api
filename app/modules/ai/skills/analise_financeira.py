"""Skills de análise financeira: projeção de caixa e custo das formas de pagamento."""
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.permissions import Permissao
from app.modules.ai.skills.base import skill
from app.modules.ai.skills.periodo import parametros_periodo, resolver_periodo
from app.modules.financeiros.models import FinanceiroTitulo, FormaPagamento
from app.modules.pessoas.models import Pessoa
from app.modules.vendas.models import Venda, VendaPagamento

# Um título vencido continua "pendente": vencido é calculado pela data.
STATUS_EM_ABERTO = ("pendente", "atrasado")

FAIXAS_ATRASO = [(1, 30), (31, 60), (61, 90)]


@skill(
    name="projetar_fluxo_de_caixa",
    permissao=Permissao.FINANCEIRO_LER,
    description=(
        "Projeta o fluxo de caixa das próximas semanas com base nos títulos em aberto: quanto entra, "
        "quanto sai e o saldo acumulado semana a semana. Inclui o aging dos vencidos (atraso de 1-30, "
        "31-60, 61-90 e mais de 90 dias). Use para perguntas sobre caixa futuro, se o dinheiro vai "
        "faltar, inadimplência ou contas atrasadas."
    ),
    parameters={
        "type": "object",
        "properties": {
            "semanas": {
                "type": "integer",
                "description": "Quantas semanas projetar à frente (padrão: 8, máximo: 26).",
            },
        },
    },
)
def projetar_fluxo_de_caixa(db: Session, semanas: int = 8) -> dict:
    semanas_ajustadas = min(max(semanas or 8, 1), 26)
    hoje = date.today()
    limite = hoje + timedelta(weeks=semanas_ajustadas)

    linhas = db.execute(
        select(
            FinanceiroTitulo.tipo,
            FinanceiroTitulo.data_vencimento,
            func.coalesce(func.sum(FinanceiroTitulo.valor), 0),
        )
        .where(
            FinanceiroTitulo.status.in_(STATUS_EM_ABERTO),
            FinanceiroTitulo.data_vencimento >= hoje,
            FinanceiroTitulo.data_vencimento <= limite,
        )
        .group_by(FinanceiroTitulo.tipo, FinanceiroTitulo.data_vencimento)
    ).all()

    baldes: dict[int, dict] = {}
    for indice in range(semanas_ajustadas):
        inicio = hoje + timedelta(weeks=indice)
        fim = inicio + timedelta(days=6)
        baldes[indice] = {
            "semana": f"{inicio.strftime('%d/%m')} a {fim.strftime('%d/%m')}",
            "a_receber": 0.0,
            "a_pagar": 0.0,
        }

    for tipo, vencimento, total in linhas:
        venc = vencimento if isinstance(vencimento, date) else date.fromisoformat(str(vencimento))
        indice = (venc - hoje).days // 7
        if indice in baldes:
            chave = "a_receber" if tipo == "receita" else "a_pagar"
            baldes[indice][chave] += float(total or 0)

    projecao, acumulado = [], 0.0
    for indice in sorted(baldes):
        balde = baldes[indice]
        saldo_semana = balde["a_receber"] - balde["a_pagar"]
        acumulado += saldo_semana
        projecao.append({
            "semana": balde["semana"],
            "a_receber": round(balde["a_receber"], 2),
            "a_pagar": round(balde["a_pagar"], 2),
            "saldo_da_semana": round(saldo_semana, 2),
            "saldo_acumulado": round(acumulado, 2),
        })

    # Aging dos vencidos, por faixa de atraso
    aging = []
    for inicio_dias, fim_dias in FAIXAS_ATRASO:
        faixa = db.execute(
            select(FinanceiroTitulo.tipo, func.coalesce(func.sum(FinanceiroTitulo.valor), 0), func.count())
            .where(
                FinanceiroTitulo.status.in_(STATUS_EM_ABERTO),
                FinanceiroTitulo.data_vencimento <= hoje - timedelta(days=inicio_dias),
                FinanceiroTitulo.data_vencimento >= hoje - timedelta(days=fim_dias),
            )
            .group_by(FinanceiroTitulo.tipo)
        ).all()
        aging.append({
            "faixa": f"{inicio_dias} a {fim_dias} dias",
            "a_receber": round(sum(float(v) for t, v, _ in faixa if t == "receita"), 2),
            "a_pagar": round(sum(float(v) for t, v, _ in faixa if t == "despesa"), 2),
            "quantidade": sum(q for _, _, q in faixa),
        })

    acima_90 = db.execute(
        select(FinanceiroTitulo.tipo, func.coalesce(func.sum(FinanceiroTitulo.valor), 0), func.count())
        .where(
            FinanceiroTitulo.status.in_(STATUS_EM_ABERTO),
            FinanceiroTitulo.data_vencimento < hoje - timedelta(days=90),
        )
        .group_by(FinanceiroTitulo.tipo)
    ).all()
    aging.append({
        "faixa": "mais de 90 dias",
        "a_receber": round(sum(float(v) for t, v, _ in acima_90 if t == "receita"), 2),
        "a_pagar": round(sum(float(v) for t, v, _ in acima_90 if t == "despesa"), 2),
        "quantidade": sum(q for _, _, q in acima_90),
    })

    primeira_semana_negativa = next(
        (p["semana"] for p in projecao if p["saldo_acumulado"] < 0), None
    )

    return {
        "projecao_semanal": projecao,
        "saldo_final_projetado": projecao[-1]["saldo_acumulado"] if projecao else 0.0,
        "primeira_semana_com_saldo_negativo": primeira_semana_negativa,
        "aging_de_vencidos": aging,
        "observacao": (
            "A projeção considera apenas títulos em aberto, pela data de vencimento. Não inclui o "
            "saldo atual em conta, que o sistema não controla."
        ),
    }


@skill(
    name="analisar_formas_de_pagamento",
    permissao=Permissao.FINANCEIRO_LER,
    description=(
        "Mostra quanto cada forma de pagamento representa nas vendas de um período e quanto se perde "
        "em taxas de operadora, com o percentual efetivo e o prazo de recebimento. Use para perguntas "
        "sobre taxas, custo das maquininhas, qual forma é mais usada ou onde a empresa perde dinheiro."
    ),
    parameters={
        "type": "object",
        "properties": parametros_periodo(),
    },
)
def analisar_formas_de_pagamento(
    db: Session,
    periodo: str | None = None,
    data_inicio: str | None = None,
    data_fim: str | None = None,
) -> dict:
    try:
        janela = resolver_periodo(periodo, data_inicio, data_fim)
    except ValueError as erro:
        return {"erro": str(erro)}

    linhas = db.execute(
        select(
            FormaPagamento.id,
            FormaPagamento.nome,
            FormaPagamento.dias_recebimento,
            FormaPagamento.numero_parcelas,
            func.count(VendaPagamento.id),
            func.coalesce(func.sum(VendaPagamento.valor), 0),
            func.coalesce(func.sum(VendaPagamento.valor_taxa), 0),
        )
        .join(VendaPagamento, VendaPagamento.forma_pagamento_id == FormaPagamento.id)
        .join(Venda, Venda.id == VendaPagamento.venda_id)
        .where(Venda.status == "concluida", *janela.filtros(Venda.data_venda))
        .group_by(
            FormaPagamento.id, FormaPagamento.nome,
            FormaPagamento.dias_recebimento, FormaPagamento.numero_parcelas,
        )
        .order_by(func.sum(VendaPagamento.valor).desc())
    ).all()

    if not linhas:
        return {
            "periodo_analisado": janela.rotulo,
            "mensagem": "Nenhum pagamento registrado em vendas concluídas neste período.",
            "formas": [],
        }

    total_movimentado = sum(float(linha[5] or 0) for linha in linhas)
    total_taxas = sum(float(linha[6] or 0) for linha in linhas)

    formas = []
    for fp_id, nome, dias, parcelas, qtd, valor, taxa in linhas:
        valor, taxa = float(valor or 0), float(taxa or 0)
        formas.append({
            "forma_pagamento_id": fp_id,
            "forma": nome,
            "transacoes": qtd,
            "valor_movimentado": round(valor, 2),
            "participacao_percentual": round(valor / total_movimentado * 100, 2) if total_movimentado else 0.0,
            "total_taxas": round(taxa, 2),
            "taxa_efetiva_percentual": round(taxa / valor * 100, 2) if valor else 0.0,
            "valor_liquido": round(valor - taxa, 2),
            "prazo_recebimento": (
                f"{parcelas}x a partir de D+{dias}" if parcelas > 1 else
                "à vista (D+0)" if dias == 0 else f"D+{dias}"
            ),
        })

    mais_cara = max(formas, key=lambda f: f["total_taxas"])
    return {
        "periodo_analisado": janela.rotulo,
        "total_movimentado": round(total_movimentado, 2),
        "total_perdido_em_taxas": round(total_taxas, 2),
        "taxa_media_percentual": round(total_taxas / total_movimentado * 100, 2) if total_movimentado else 0.0,
        "forma_com_maior_custo": mais_cara["forma"] if mais_cara["total_taxas"] > 0 else None,
        "formas": formas,
    }
