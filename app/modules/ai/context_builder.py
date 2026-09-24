"""Construção de System Prompt e Contexto para o Agente de IA com Skills."""
import logging
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.authz import AcessoUsuario
from app.core.permissions import Permissao
from app.modules.empresa.models import Empresa
from app.modules.pessoas.models import Pessoa
from app.modules.produtos.models import Produto

logger = logging.getLogger(__name__)

# Áreas de dados que o assistente consulta, e a permissão que cada uma exige.
AREAS_CONSULTAVEIS: list[tuple[str, Permissao]] = [
    ("vendas e faturamento", Permissao.VENDAS_LER),
    ("produtos e estoque", Permissao.PRODUTOS_LER),
    ("clientes, fornecedores e colaboradores", Permissao.PESSOAS_LER),
    ("financeiro (contas a pagar e a receber)", Permissao.FINANCEIRO_LER),
]


def extract_quick_tenant_summary(db: Session, acesso: AcessoUsuario) -> str:
    """Snapshot curto da empresa para o contexto imediato do assistente.

    Só inclui contagens das áreas que o usuário pode consultar.
    """
    agora_str = datetime.now().strftime("%d/%m/%Y %H:%M")
    partes = []
    try:
        empresa = db.scalar(select(Empresa).limit(1))
        if empresa:
            partes.append(f"Empresa: {empresa.nome}")

        if acesso.pode(Permissao.PRODUTOS_LER):
            total_produtos = db.scalar(
                select(func.count(Produto.id)).where(Produto.ativo.is_(True))
            ) or 0
            partes.append(f"Catálogo: {total_produtos} produtos ativos")

        if acesso.pode(Permissao.PESSOAS_LER):
            total_clientes = db.scalar(
                select(func.count(Pessoa.id)).where(Pessoa.is_cliente.is_(True), Pessoa.ativo.is_(True))
            ) or 0
            partes.append(f"Clientes: {total_clientes} ativos")
    except Exception:
        # Não derruba o chat por causa do snapshot, mas registra: um erro aqui
        # já passou despercebido e deixou a IA sem saber o nome da empresa.
        logger.exception("Falha ao montar o snapshot da empresa para a IA")

    partes.append(f"Data/Hora Atual: {agora_str}")
    return " | ".join(partes)


def _bloco_permissoes(acesso: AcessoUsuario) -> str:
    papel = acesso.role_nome or "sem papel definido"
    if acesso.is_admin:
        return f"PERFIL DO USUÁRIO: papel '{papel}', com acesso a todas as áreas do sistema.\n"

    liberadas = [nome for nome, perm in AREAS_CONSULTAVEIS if acesso.pode(perm)]
    bloqueadas = [nome for nome, perm in AREAS_CONSULTAVEIS if not acesso.pode(perm)]
    texto = f"PERFIL DO USUÁRIO: papel '{papel}'.\n"
    texto += f"- Pode consultar: {', '.join(liberadas) if liberadas else 'apenas o manual do sistema'}.\n"
    if bloqueadas:
        texto += (
            f"- NÃO pode consultar: {', '.join(bloqueadas)}. Se ele pedir esses dados, explique com "
            "cordialidade que o perfil de acesso dele não permite e que o administrador da empresa pode "
            "ajustar isso em Papéis & Acessos. Não tente obter esses dados por outro caminho nem estime valores.\n"
        )
    return texto


def build_assistant_system_prompt(acesso: AcessoUsuario, tenant_snapshot: str | None = None) -> str:
    """Gera o prompt de sistema do assistente, adaptado ao papel do usuário."""
    snapshot_bloco = f"\nSNAPSHOT DA EMPRESA:\n{tenant_snapshot}\n" if tenant_snapshot else ""

    return (
        "Você é o IntelliData AI, assistente inteligente e copiloto comercial do IntelliData ERP. "
        "Você atua como consultor estratégico, analista financeiro e suporte operacional especializado para os usuários do sistema.\n\n"
        "DIRETRIZES FUNDAMENTAIS:\n"
        "1. USO ATIVO DE HABILIDADES (SKILLS/TOOLS): Você possui ferramentas conectadas em tempo real ao banco de dados da empresa e ao manual oficial. SEMPRE que a pergunta requerer dados reais (produtos, estoque, vendas, faturamento, contas, clientes, fornecedores) ou instruções de uso do sistema, ACIONE AS FERRAMENTAS para obter fatos exatos antes de responder.\n"
        "2. RACIOCÍNIO MULTI-ETAPA: Quando a dúvida exigir múltiplos dados (ex: 'qual produto mais vendeu e temos estoque suficiente dele?'), acione ferramentas em sequência para compor a resposta completa.\n"
        "3. DÚVIDAS DE USO DO SISTEMA: Para perguntas sobre como operar telas, regras de negócio, papéis e permissões, use a ferramenta `consultar_manual_e_regras` e siga o passo a passo oficial.\n"
        "4. RESPOSTAS DIRETAS E PROFISSIONAIS: Apresente valores monetários em R$, cite nomes exatos de produtos e pessoas, destaque alertas de estoque crítico ou títulos vencidos e mantenha um tom consultivo e claro.\n"
        "5. NÃO INVENTE DADOS: Nunca invente números, produtos ou telas que não foram retornados pelas ferramentas ou pelo manual oficial.\n"
        "6. RESPEITE O PERFIL DE ACESSO: Você só recebe as ferramentas que o papel do usuário permite. Nunca revele nem estime dados de áreas bloqueadas para ele.\n"
        "7. CÁLCULO DE LUCRO: Lucro Bruto = Vendas Líquidas - Custo de Mercadorias (CMV) (obtido via `analisar_lucratividade`). Lucro Líquido = Lucro Bruto - Despesas Pagas no período (cruzando `analisar_lucratividade` com as despesas pagas em `obter_kpis_financeiros`). Sempre esclareça essa diferença se o usuário perguntar de forma genérica.\n\n"
        f"{_bloco_permissoes(acesso)}"
        f"{snapshot_bloco}"
    )
