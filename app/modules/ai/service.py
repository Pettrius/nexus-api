from datetime import datetime
from decimal import Decimal
import json
from typing import Iterator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.ai import config_service, conversations_service
from app.modules.ai.context_builder import (
    build_assistant_system_prompt,
    extract_tenant_business_context,
)
from app.modules.ai.providers import get_llm_provider
from app.modules.financeiros.models import FinanceiroTitulo
from app.modules.produtos.models import Produto
from app.modules.vendas.models import Venda, ItemVenda


def _montar_mensagens_chat(
    db: Session,
    prompt: str,
    contexto_adicional: str | None = None,
    historico: list[dict] | None = None,
) -> list[dict]:
    """Compõe a sequência de mensagens completa (system prompt com dados em tempo real + histórico + prompt atual)."""
    contexto_banco = extract_tenant_business_context(db, prompt)
    system_prompt = build_assistant_system_prompt(contexto_banco)

    messages = [{"role": "system", "content": system_prompt}]

    if historico:
        for msg in historico:
            if isinstance(msg, dict) and "role" in msg and "content" in msg:
                messages.append({"role": msg["role"], "content": msg["content"]})

    user_content = prompt
    if contexto_adicional:
        user_content = f"Contexto adicional da tela/aplicação:\n{contexto_adicional}\n\nPergunta do usuário:\n{prompt}"

    messages.append({"role": "user", "content": user_content})
    return messages


def chat_com_assistente(
    db: Session,
    prompt: str,
    contexto_adicional: str | None = None,
    historico: list[dict] | None = None,
    provedor: str | None = None,
    modelo: str | None = None,
) -> tuple[str, str, str]:
    """Responde consultas sobre dados reais de gestão comercial do tenant via LLM Provider."""
    messages = _montar_mensagens_chat(
        db=db,
        prompt=prompt,
        contexto_adicional=contexto_adicional,
        historico=historico,
    )
    llm = get_llm_provider(db=db, provedor=provedor, modelo=modelo)
    resposta = llm.generate(messages)
    return resposta, llm.provider_id, llm.model_name


def processar_chat(
    db: Session,
    usuario_id: int,
    prompt: str,
    conversa_id: int | None = None,
    contexto_adicional: str | None = None,
    historico_manual: list[dict] | None = None,
    provedor: str | None = None,
    modelo: str | None = None,
) -> dict:
    """Orquestra a conversa no chat: recupera histórico, persiste pergunta, chama o LLM e persiste a resposta."""
    if conversa_id is not None:
        conversa = conversations_service.get_conversation_or_404(db, conversa_id, usuario_id)
        historico_para_ia = conversations_service.get_recent_history(db, conversa.id, limit=10)
    else:
        titulo = conversations_service.generate_conversation_title(prompt)
        conversa = conversations_service.create_conversation(db, usuario_id, titulo)
        historico_para_ia = historico_manual or []

    # 1. Salva a mensagem do usuário
    msg_user = conversations_service.save_message(
        db=db,
        conversa_id=conversa.id,
        role="user",
        content=prompt,
    )

    # 2. Executa a inferência no provedor selecionado
    resposta_ia, prov_usado, mod_usado = chat_com_assistente(
        db=db,
        prompt=prompt,
        contexto_adicional=contexto_adicional,
        historico=historico_para_ia,
        provedor=provedor,
        modelo=modelo,
    )

    # 3. Salva a resposta do assistente
    msg_assistant = conversations_service.save_message(
        db=db,
        conversa_id=conversa.id,
        role="assistant",
        content=resposta_ia,
        model=f"{prov_usado}:{mod_usado}",
    )
    conversations_service.touch_conversation(db, conversa.id)

    return {
        "resposta": resposta_ia,
        "modelo": mod_usado,
        "provedor": prov_usado,
        "status": "sucesso",
        "conversa_id": conversa.id,
        "titulo": conversa.titulo,
        "mensagem_usuario_id": msg_user.id,
        "mensagem_assistente_id": msg_assistant.id,
    }


def processar_chat_stream(
    db: Session,
    usuario_id: int,
    prompt: str,
    conversa_id: int | None = None,
    contexto_adicional: str | None = None,
    historico_manual: list[dict] | None = None,
    provedor: str | None = None,
    modelo: str | None = None,
) -> Iterator[str]:
    """
    Gera chunks de resposta em tempo real via Server-Sent Events (SSE).
    Ao concluir o streaming, persiste a mensagem completa e atualiza o histórico no banco de dados.
    """
    if conversa_id is not None:
        conversa = conversations_service.get_conversation_or_404(db, conversa_id, usuario_id)
        historico_para_ia = conversations_service.get_recent_history(db, conversa.id, limit=10)
    else:
        titulo = conversations_service.generate_conversation_title(prompt)
        conversa = conversations_service.create_conversation(db, usuario_id, titulo)
        historico_para_ia = historico_manual or []

    # 1. Salva mensagem do usuário
    msg_user = conversations_service.save_message(
        db=db,
        conversa_id=conversa.id,
        role="user",
        content=prompt,
    )

    # 2. Prepara mensagens e provider
    messages = _montar_mensagens_chat(
        db=db,
        prompt=prompt,
        contexto_adicional=contexto_adicional,
        historico=historico_para_ia,
    )
    llm = get_llm_provider(db=db, provedor=provedor, modelo=modelo)

    # 3. Notifica início com metadados
    init_event = {
        "type": "init",
        "conversa_id": conversa.id,
        "titulo": conversa.titulo,
        "provedor": llm.provider_id,
        "modelo": llm.model_name,
        "mensagem_usuario_id": msg_user.id,
    }
    yield f"data: {json.dumps(init_event, ensure_ascii=False)}\n\n"

    # 4. Transmite chunks
    chunks_acumulados = []
    for chunk in llm.stream(messages):
        chunks_acumulados.append(chunk)
        chunk_event = {
            "type": "chunk",
            "delta": chunk,
        }
        yield f"data: {json.dumps(chunk_event, ensure_ascii=False)}\n\n"

    resposta_completa = "".join(chunks_acumulados).strip()

    # 5. Salva resposta completa no banco ao terminar
    msg_assistant = conversations_service.save_message(
        db=db,
        conversa_id=conversa.id,
        role="assistant",
        content=resposta_completa,
        model=f"{llm.provider_id}:{llm.model_name}",
    )
    conversations_service.touch_conversation(db, conversa.id)

    # 6. Evento finalizador de conclusão
    done_event = {
        "type": "done",
        "conversa_id": conversa.id,
        "mensagem_assistente_id": msg_assistant.id,
    }
    yield f"data: {json.dumps(done_event, ensure_ascii=False)}\n\n"


def gerar_insights_vendas(db: Session, provedor: str | None = None, modelo: str | None = None) -> dict:
    """Coleta métricas comerciais do tenant no banco de dados e gera relatório executivo estruturado."""
    total_vendas = db.scalar(select(func.count(Venda.id))) or 0
    faturamento_bruto = db.scalar(select(func.sum(Venda.valor_sem_desconto))) or Decimal("0")
    faturamento_liquido = db.scalar(select(func.sum(Venda.valor_liquido))) or Decimal("0")
    total_descontos = faturamento_bruto - faturamento_liquido

    vendas_concluidas = db.scalar(select(func.count(Venda.id)).where(Venda.status == "concluida")) or 0
    vendas_canceladas = db.scalar(select(func.count(Venda.id)).where(Venda.status == "cancelada")) or 0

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

    llm = get_llm_provider(db=db, provedor=provedor, modelo=modelo)
    resposta_ia = llm.generate([
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": prompt_contexto},
    ])

    resumo = resposta_ia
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
        "modelo": llm.model_name,
        "provedor": llm.provider_id,
        "data_geracao": datetime.now().isoformat(),
    }


def gerar_sugestoes_estoque(db: Session, provedor: str | None = None, modelo: str | None = None) -> dict:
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

    llm = get_llm_provider(db=db, provedor=provedor, modelo=modelo)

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
        parecer_geral = llm.generate([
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
        "modelo": llm.model_name,
        "provedor": llm.provider_id,
    }
