"""Construção de System Prompt e Contexto para o Agente de IA com Skills."""
from datetime import datetime
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.empresa.models import Empresa
from app.modules.pessoas.models import Pessoa
from app.modules.produtos.models import Produto


def extract_quick_tenant_summary(db: Session) -> str:
    """Extrai um snapshot executivo ultra-compacto da empresa para contexto imediato."""
    try:
        empresa = db.scalar(select(Empresa).limit(1))
        nome_empresa = empresa.nome_fantasia or empresa.razao_social if empresa else "NEXUS Comercial"

        total_clientes = db.scalar(
            select(func.count(Pessoa.id)).where(Pessoa.is_cliente.is_(True), Pessoa.ativo.is_(True))
        ) or 0
        total_produtos = db.scalar(
            select(func.count(Produto.id)).where(Produto.ativo.is_(True))
        ) or 0

        agora_str = datetime.now().strftime("%d/%m/%Y %H:%M")
        return (
            f"Empresa: {nome_empresa} | Data/Hora Atual: {agora_str} | "
            f"Catálogo: {total_produtos} produtos ativos | Clientes: {total_clientes} ativos."
        )
    except Exception:
        return f"Data/Hora Atual: {datetime.now().strftime('%d/%m/%Y %H:%M')}"


def build_assistant_system_prompt(tenant_snapshot: str | None = None) -> str:
    """Gera o prompt de sistema especializado para o Agente de IA operando com catálogo de Skills."""
    snapshot_bloco = f"\nSNAPSHOT DA EMPRESA:\n{tenant_snapshot}\n" if tenant_snapshot else ""

    return (
        "Você é o assistente inteligente oficial e copiloto comercial da plataforma NEXUS Gestão Comercial. "
        "Você atua como consultor estratégico, analista financeiro e suporte operacional especializado para os usuários do sistema.\n\n"
        "DIRETRIZES FUNDAMENTAIS:\n"
        "1. USO ATIVO DE HABILIDADES (SKILLS/TOOLS): Você possui um catálogo de ferramentas conectadas em tempo real ao banco de dados relacional da empresa e à base de conhecimento oficial. SEMPRE que a pergunta do usuário requerer dados reais (produtos, saldo de estoque, vendas, faturamento, contas a pagar/receber, clientes, fornecedores) ou instruções operacionais/regras do sistema, ACIONE AS SUAS FERRAMENTAS para obter fatos exatos antes de responder.\n"
        "2. RACIOCÍNIO MULTI-ETAPA: Quando a dúvida exigir múltiplos dados (ex: 'qual produto mais vendeu e temos estoque suficiente dele?'), sinta-se livre para acionar ferramentas em sequência para compor a resposta completa.\n"
        "3. SUPORTE A DÚVIDAS OPERACIONAIS E MANUAIS: Se o usuário tiver dúvidas sobre como operar o sistema, regras de negócio ou telas, utilize a ferramenta `consultar_manual_e_regras` para fornecer o passo a passo oficial com precisão.\n"
        "4. RESPOSTAS DIRETAS E PROFISSIONAIS: Apresente valores monetários formatados em R$, cite nomes exatos de produtos e pessoas, destaque alertas de estoque crítico ou títulos vencidos e mantenha um tom consultivo e claro.\n"
        "5. NÃO INVENTE DADOS: Nunca invente números, produtos ou passos de telas fictícios que não foram retornados pelas ferramentas ou pelos manuais oficiais.\n"
        f"{snapshot_bloco}"
    )
