"""Skills de análise de carteira, evolução temporal e desempenho da equipe."""
from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.permissions import Permissao
from app.modules.ai.skills.base import skill
from app.modules.ai.skills.periodo import parametros_periodo, resolver_periodo, variacao
from app.modules.pessoas.models import Pessoa
from app.modules.vendas.models import Venda


@skill(
    name="analisar_clientes",
    permissao=(Permissao.VENDAS_LER, Permissao.PESSOAS_LER),
    description=(
        "Analisa a carteira de clientes de um período: quem mais compra, ticket médio por cliente, "
        "curva ABC (quais clientes concentram 80% da receita) e clientes inativos, que compravam e "
        "pararam. Use para perguntas sobre melhores clientes, concentração de receita ou quem sumiu."
    ),
    parameters={
        "type": "object",
        "properties": {
            **parametros_periodo(),
            "dias_inatividade": {
                "type": "integer",
                "description": "Dias sem comprar para o cliente ser considerado inativo (padrão: 60).",
            },
            "limite": {
                "type": "integer",
                "description": "Quantos clientes listar (padrão: 10, máximo: 30).",
            },
        },
    },
)
def analisar_clientes(
    db: Session,
    periodo: str | None = None,
    data_inicio: str | None = None,
    data_fim: str | None = None,
    dias_inatividade: int = 60,
    limite: int = 10,
) -> dict:
    try:
        janela = resolver_periodo(periodo, data_inicio, data_fim)
    except ValueError as erro:
        return {"erro": str(erro)}

    limite_ajustado = min(max(limite or 10, 1), 30)

    linhas = db.execute(
        select(
            Venda.cliente_id,
            Pessoa.nome,
            func.count(Venda.id),
            func.coalesce(func.sum(Venda.valor_liquido), 0),
            func.max(Venda.data_venda),
        )
        .outerjoin(Pessoa, Pessoa.id == Venda.cliente_id)
        .where(Venda.status == "concluida", *janela.filtros(Venda.data_venda))
        .group_by(Venda.cliente_id, Pessoa.nome)
        .order_by(func.sum(Venda.valor_liquido).desc())
    ).all()

    identificados = [linha for linha in linhas if linha[0] is not None]
    receita_total = sum(float(linha[3] or 0) for linha in linhas)
    receita_identificada = sum(float(linha[3] or 0) for linha in identificados)

    # Curva ABC: A concentra até 80% da receita acumulada, B até 95%, C o resto.
    clientes, acumulado = [], 0.0
    for cliente_id, nome, qtd, receita, ultima in identificados:
        receita = float(receita or 0)
        # A classe é decidida pelo acumulado ANTES deste cliente: quem cruza a
        # linha dos 80% ainda faz parte do grupo A, como manda a curva ABC.
        participacao = acumulado / receita_identificada * 100 if receita_identificada else 0
        acumulado += receita
        clientes.append({
            "cliente_id": cliente_id,
            "cliente_nome": nome or f"Cliente #{cliente_id}",
            "compras": qtd,
            "receita": round(receita, 2),
            "ticket_medio": round(receita / qtd, 2) if qtd else 0.0,
            "ultima_compra": ultima.strftime("%d/%m/%Y") if ultima else None,
            "classe_abc": "A" if participacao <= 80 else "B" if participacao <= 95 else "C",
        })

    # Inativos: têm histórico de compra, mas nada recente.
    limite_inatividade = datetime.now() - timedelta(days=dias_inatividade)
    inativos_linhas = db.execute(
        select(
            Venda.cliente_id,
            Pessoa.nome,
            func.max(Venda.data_venda),
            func.coalesce(func.sum(Venda.valor_liquido), 0),
        )
        .join(Pessoa, Pessoa.id == Venda.cliente_id)
        .where(Venda.status == "concluida")
        .group_by(Venda.cliente_id, Pessoa.nome)
        .having(func.max(Venda.data_venda) < limite_inatividade)
        .order_by(func.sum(Venda.valor_liquido).desc())
        .limit(limite_ajustado)
    ).all()

    hoje = date.today()
    inativos = [
        {
            "cliente_id": cliente_id,
            "cliente_nome": nome,
            "ultima_compra": ultima.strftime("%d/%m/%Y") if ultima else None,
            "dias_sem_comprar": (hoje - ultima.date()).days if ultima else None,
            "receita_historica": round(float(total or 0), 2),
        }
        for cliente_id, nome, ultima, total in inativos_linhas
    ]

    classe_a = [c for c in clientes if c["classe_abc"] == "A"]
    return {
        "periodo_analisado": janela.rotulo,
        "clientes_ativos_no_periodo": len(clientes),
        "receita_total": round(receita_total, 2),
        "receita_sem_cliente_identificado": round(receita_total - receita_identificada, 2),
        "concentracao": (
            f"{len(classe_a)} cliente(s) classe A concentram até 80% da receita identificada"
            if classe_a else "sem receita identificada por cliente no período"
        ),
        "melhores_clientes": clientes[:limite_ajustado],
        "clientes_inativos": inativos,
        "criterio_inatividade": f"sem comprar há mais de {dias_inatividade} dias",
    }


@skill(
    name="analisar_evolucao_vendas",
    permissao=Permissao.VENDAS_LER,
    description=(
        "Mostra a evolução das vendas ao longo do tempo, agrupada por dia, semana ou mês, com o "
        "melhor período e a tendência (se a segunda metade vendeu mais que a primeira). Use para "
        "perguntas sobre evolução, tendência, crescimento, sazonalidade ou melhor dia e mês."
    ),
    parameters={
        "type": "object",
        "properties": {
            **parametros_periodo(),
            "agrupar_por": {
                "type": "string",
                "enum": ["dia", "semana", "mes"],
                "description": "Granularidade da série (padrão: dia).",
            },
        },
    },
)
def analisar_evolucao_vendas(
    db: Session,
    periodo: str | None = None,
    data_inicio: str | None = None,
    data_fim: str | None = None,
    agrupar_por: str = "dia",
) -> dict:
    try:
        janela = resolver_periodo(periodo, data_inicio, data_fim)
    except ValueError as erro:
        return {"erro": str(erro)}

    # func.date() se comporta igual em MySQL e SQLite. O agrupamento maior é
    # feito sobre os totais diários: a soma continua no banco e o código
    # continua portável entre os dois.
    dia = func.date(Venda.data_venda)
    linhas = db.execute(
        select(dia, func.count(Venda.id), func.coalesce(func.sum(Venda.valor_liquido), 0))
        .where(Venda.status == "concluida", *janela.filtros(Venda.data_venda))
        .group_by(dia)
        .order_by(dia)
    ).all()

    if not linhas:
        return {
            "periodo_analisado": janela.rotulo,
            "mensagem": "Nenhuma venda concluída neste período.",
            "serie": [],
        }

    baldes: dict[str, dict] = {}
    for dia_valor, qtd, receita in linhas:
        d = dia_valor if isinstance(dia_valor, date) else date.fromisoformat(str(dia_valor))
        if agrupar_por == "mes":
            chave, rotulo = d.strftime("%Y-%m"), d.strftime("%m/%Y")
        elif agrupar_por == "semana":
            segunda = d - timedelta(days=d.weekday())
            chave, rotulo = segunda.isoformat(), f"semana de {segunda.strftime('%d/%m')}"
        else:
            chave, rotulo = d.isoformat(), d.strftime("%d/%m/%Y")

        balde = baldes.setdefault(chave, {"periodo": rotulo, "vendas": 0, "faturamento": 0.0})
        balde["vendas"] += qtd
        balde["faturamento"] += float(receita or 0)

    serie = [{**b, "faturamento": round(b["faturamento"], 2)} for _, b in sorted(baldes.items())]
    faturamentos = [b["faturamento"] for b in serie]
    metade = len(faturamentos) // 2

    resultado = {
        "periodo_analisado": janela.rotulo,
        "agrupado_por": agrupar_por,
        "serie": serie,
        "faturamento_total": round(sum(faturamentos), 2),
        "media_por_periodo": round(sum(faturamentos) / len(faturamentos), 2),
        "melhor_periodo": max(serie, key=lambda b: b["faturamento"]),
    }

    primeira, segunda = faturamentos[:metade], faturamentos[metade:]
    if primeira and segunda:
        media_inicio = sum(primeira) / len(primeira)
        media_fim = sum(segunda) / len(segunda)
        resultado["tendencia"] = {
            "media_primeira_metade": round(media_inicio, 2),
            "media_segunda_metade": round(media_fim, 2),
            **variacao(media_fim, media_inicio),
        }
    return resultado


@skill(
    name="analisar_desempenho_vendedores",
    permissao=(Permissao.VENDAS_LER, Permissao.PESSOAS_LER),
    description=(
        "Compara o desempenho dos vendedores em um período: número de vendas, faturamento, ticket "
        "médio e desconto médio concedido. Use para perguntas sobre quem vendeu mais, produtividade "
        "da equipe ou quem concede mais desconto."
    ),
    parameters={
        "type": "object",
        "properties": parametros_periodo(),
    },
)
def analisar_desempenho_vendedores(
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
            Venda.vendedor_id,
            Pessoa.nome,
            func.count(Venda.id),
            func.coalesce(func.sum(Venda.valor_liquido), 0),
            func.coalesce(func.avg(Venda.percentual_desconto), 0),
        )
        .outerjoin(Pessoa, Pessoa.id == Venda.vendedor_id)
        .where(Venda.status == "concluida", *janela.filtros(Venda.data_venda))
        .group_by(Venda.vendedor_id, Pessoa.nome)
        .order_by(func.sum(Venda.valor_liquido).desc())
    ).all()

    vendedores, sem_vendedor = [], None
    for vendedor_id, nome, qtd, receita, desconto_medio in linhas:
        dados = {
            "vendedor_id": vendedor_id,
            "vendedor_nome": nome or "Não informado",
            "vendas": qtd,
            "faturamento": round(float(receita or 0), 2),
            "ticket_medio": round(float(receita or 0) / qtd, 2) if qtd else 0.0,
            "desconto_medio_percentual": round(float(desconto_medio or 0), 2),
        }
        if vendedor_id is None:
            sem_vendedor = dados
        else:
            vendedores.append(dados)

    return {
        "periodo_analisado": janela.rotulo,
        "vendedores": vendedores,
        "vendas_sem_vendedor_informado": sem_vendedor,
        "observacao": (
            "Vendas sem vendedor informado aparecem em separado. Se esse volume for alto, o campo "
            "de vendedor provavelmente não está sendo preenchido no PDV."
        ),
    }
