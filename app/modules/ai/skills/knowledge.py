"""Skills do Agente de IA para consulta ao repositório de conhecimento (manuais, regras de negócio e documentação)."""
from app.modules.ai.knowledge import list_available_topics, read_knowledge_document
from app.modules.ai.skills.base import skill


@skill(
    name="consultar_manual_e_regras",
    description=(
        "Consulta o repositório oficial de conhecimento do sistema NEXUS. "
        "Permite obter instruções passo a passo de como usar telas/módulos, regras de negócio/fórmulas de cálculo e documentação da API."
    ),
    parameters={
        "type": "object",
        "properties": {
            "categoria": {
                "type": "string",
                "enum": ["manual", "api"],
                "description": "Categoria da documentação: 'manual' (para regras, módulos e fluxos) ou 'api' (para rotas)",
            },
            "topico": {
                "type": "string",
                "enum": ["modulos_sistema", "fluxos_operacionais", "regras_negocio", "api_referencia"],
                "description": "Nome do tópico específico a ler.",
            },
            "termo_busca": {
                "type": "string",
                "description": "Palavra-chave opcional para filtrar a seção relevante do documento",
            },
        },
        "required": ["categoria", "topico"],
    },
    requires_db=False,
)
def consultar_manual_e_regras(
    categoria: str,
    topico: str,
    termo_busca: str | None = None,
) -> dict:
    conteudo = read_knowledge_document(categoria=categoria, topic=topico)
    if not conteudo:
        topicos_disponiveis = list_available_topics()
        return {
            "erro": f"Documento '{topico}' não encontrado na categoria '{categoria}'.",
            "topicos_disponiveis": topicos_disponiveis,
        }

    # Se houver termo de busca, filtra parágrafos ou seções correspondentes
    if termo_busca and termo_busca.strip():
        termo = termo_busca.strip().lower()
        secoes = conteudo.split("## ")
        secoes_relevantes = [
            "## " + s for s in secoes if termo in s.lower()
        ]
        if secoes_relevantes:
            return {
                "categoria": categoria,
                "topico": topico,
                "termo_filtrado": termo,
                "conteudo": "\n\n".join(secoes_relevantes[:3]),
            }

    # Retorna o conteúdo completo (respeitando limite de caracteres para caber na janela)
    if len(conteudo) > 4000:
        conteudo = conteudo[:4000] + "\n\n... [Documento truncado para preservar tamanho do contexto] ..."

    return {
        "categoria": categoria,
        "topico": topico,
        "conteudo": conteudo,
    }


@skill(
    name="listar_topicos_conhecimento",
    description="Lista todos os manuais, guias e documentos de regras de negócio disponíveis na base de conhecimento da IA.",
    parameters={
        "type": "object",
        "properties": {},
    },
    requires_db=False,
)
def listar_topicos_conhecimento() -> dict:
    return {"categorias_e_topicos": list_available_topics()}
