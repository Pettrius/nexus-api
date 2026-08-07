from datetime import datetime
from decimal import Decimal
import httpx
from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.modules.financeiros.models import FinanceiroTitulo
from app.modules.produtos.models import Produto
from app.modules.vendas.models import Venda, ItemVenda


def _call_ollama_chat(messages: list[dict]) -> str:
    """Realiza uma chamada síncrona/assíncrona à API de chat do Ollama local."""
    url = f"{settings.OLLAMA_BASE_URL.rstrip('/')}/api/chat"
    payload = {
        "model": settings.OLLAMA_MODEL,
        "messages": messages,
        "stream": False,
        "keep_alive": "60m",
    }
    try:
        with httpx.Client(timeout=60.0) as client:
            response = client.post(url, json=payload)
            response.raise_for_status()
            data = response.json()
            return data.get("message", {}).get("content", "").strip()
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Erro ao comunicar com a IA local (Ollama em {settings.OLLAMA_BASE_URL}): {str(exc)}",
        )


def chat_com_assistente(prompt: str, contexto_adicional: str | None = None) -> str:
    """Responde dúvidas gerais e auxilia nas operações de gestão comercial."""
    system_prompt = (
        "Você é o assistente inteligente oficial da plataforma NEXUS Gestão Comercial. "
        "Sua missão é ajudar gerentes, vendedores e administradores a gerenciar vendas, "
        "estoque, clientes e finanças com respostas claras, profissionais e diretas."
    )
    user_content = prompt
    if contexto_adicional:
        user_content = f"Contexto do sistema:\n{contexto_adicional}\n\nPergunta do usuário:\n{prompt}"

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_content},
    ]
    return _call_ollama_chat(messages)


def gerar_insights_vendas(db: Session) -> dict:
    """Coleta métricas comerciais do tenant no banco de dados e gera relatório de insights via Ollama."""
    # Métricas de vendas
    total_vendas = db.scalar(select(func.count(Venda.id))) or 0
    faturamento_bruto = db.scalar(select(func.sum(Venda.valor_sem_desconto))) or Decimal("0")
    faturamento_liquido = db.scalar(select(func.sum(Venda.valor_liquido))) or Decimal("0")
    total_descontos = faturamento_bruto - faturamento_liquido

    vendas_concluidas = db.scalar(select(func.count(Venda.id)).where(Venda.status == "concluida")) or 0
    vendas_canceladas = db.scalar(select(func.count(Venda.id)).where(Venda.status == "cancelada")) or 0

    # Financeiro
    receitas_pendentes = db.scalar(
        select(func.sum(FinanceiroTitulo.valor)).where(
            FinanceiroTitulo.tipo == "receita", FinanceiroTitulo.status == "pendente"
        )
    ) or Decimal("0")
    despesas_pendentes = db.scalar(
        select(func.sum(FinanceiroTitulo.valor)).where(
            FinanceiroTitulo.tipo == "despesa", FinanceiroTitulo.status == "pendente"
        )
    ) or Decimal("0")

    # Produtos mais vendidos (top 5 por quantidade)
    top_produtos_rows = db.execute(
        select(Produto.nome, func.sum(ItemVenda.quantidade).label("qtd_total"))
        .join(ItemVenda, ItemVenda.produto_id == Produto.id)
        .group_by(Produto.id, Produto.nome)
        .order_by(func.sum(ItemVenda.quantidade).desc())
        .limit(5)
    ).all()
    top_produtos_str = ", ".join([f"{p[0]} ({p[1]} un)" for p in top_produtos_rows]) or "Nenhum produto vendido ainda."

    prompt_contexto = f"""
    MÉTRICAS DO NEGÓCIO PARA ANÁLISE:
    - Total de Vendas Registradas: {total_vendas} ({vendas_concluidas} concluídas, {vendas_canceladas} canceladas)
    - Faturamento Bruto: R$ {faturamento_bruto:,.2f}
    - Faturamento Líquido (após descontos e taxas): R$ {faturamento_liquido:,.2f}
    - Total Concedido em Descontos/Taxas: R$ {total_descontos:,.2f}
    - Contas a Receber Pendentes: R$ {receitas_pendentes:,.2f}
    - Contas a Pagar Pendentes: R$ {despesas_pendentes:,.2f}
    - Top Produtos Vendidos: {top_produtos_str}

    INSTRUÇÕES PARA A IA:
    Forneça um relatório executivo estruturado em 2 partes:
    1. RESUMO EXECUTIVO: Avaliação geral da saúde financeira e comercial com base nos dados.
    2. ANÁLISE DETALHADA E RECOMENDAÇÕES: Identificação de pontos fortes, alertas de risco (ex: contas a pagar vs faturamento) e 3 ações práticas recomendadas para o gestor.
    """

    system_prompt = (
        "Você é um consultor executivo sênior especialista em gestão comercial e financeira de empresas. "
        "Analise os dados fornecidos e produza um relatório estratégico objetivo. "
        "Inicie a resposta diretamente pela seção '## RESUMO EXECUTIVO' sem cabeçalhos genéricos como 'De:' ou 'Para:'."
    )

    resposta_ia = _call_ollama_chat([
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": prompt_contexto},
    ])

    resumo = resposta_ia
    # Extrai o conteúdo do Resumo Executivo para a propriedade resumo_executivo
    if "##" in resposta_ia:
        partes = resposta_ia.split("##")
        for p in partes:
            if "RESUMO EXECUTIVO" in p.upper():
                linhas_p = [l.strip() for l in p.split("\n") if l.strip() and "RESUMO EXECUTIVO" not in l.upper()]
                resumo = "\n".join(linhas_p[:3])
                break

    return {
        "resumo_executivo": resumo,
        "analise_detalhada": resposta_ia,
        "modelo": settings.OLLAMA_MODEL,
        "data_geracao": datetime.now().isoformat(),
    }


def gerar_sugestoes_estoque(db: Session) -> dict:
    """Identifica itens em situação crítica no estoque e solicita parecer da IA."""
    produtos = list(db.scalars(select(Produto).where(Produto.ativo.is_(True))).all())

    itens_criticos = []
    lista_para_prompt = []

    for p in produtos:
        saldo = float(p.saldo_atual)
        minimo = float(p.estoque_minimo)
        eh_critico = saldo <= minimo

        if eh_critico or saldo < minimo * 1.5:
            lista_para_prompt.append(f"- {p.nome} (SKU: {p.sku or 'N/A'}): Saldo Atual = {saldo}, Estoque Mínimo = {minimo}")
            itens_criticos.append({
                "produto_id": p.id,
                "produto_nome": p.nome,
                "saldo_atual": saldo,
                "estoque_minimo": minimo,
                "status_critico": eh_critico,
                "sugestao_ia": "Aguardando análise...",
            })

    if not lista_para_prompt:
        parecer_geral = "Todos os produtos estão com níveis de estoque adequados acima do estoque mínimo."
    else:
        prompt = (
            "Análise de Estoque Crítico:\n"
            + "\n".join(lista_para_prompt)
            + "\n\nCom base nesses itens que estão no limite ou abaixo do mínimo, "
            "forneça um parecer geral sobre prioridades de compra e reposição para a empresa."
        )
        system_prompt = "Você é um especialista em logística e gestão de estoque. Responda de forma concisa e direta."
        parecer_geral = _call_ollama_chat([
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt},
        ])

    for item in itens_criticos:
        if item["status_critico"]:
            item["sugestao_ia"] = f"CRÍTICO: Saldo ({item['saldo_atual']}) atingiu o limite mínimo ({item['estoque_minimo']}). Solicitar pedido de compra urgente ao fornecedor."
        else:
            item["sugestao_ia"] = f"ATENÇÃO: Estoque próximo do limite mínimo. Planejar reposição nas próximas semanas."

    return {
        "itens_analisados": len(produtos),
        "itens_criticos": itens_criticos,
        "parecer_geral_ia": parecer_geral,
        "modelo": settings.OLLAMA_MODEL,
    }
