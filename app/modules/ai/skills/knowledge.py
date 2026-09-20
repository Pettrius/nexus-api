"""Skills do Agente de IA para consulta à base de conhecimento (manuais e regras de negócio)."""
from app.modules.ai.knowledge import list_available_topics, read_knowledge_document
from app.modules.ai.skills.base import skill

LIMITE_CARACTERES = 6000

# Tópicos descobertos na inicialização a partir dos arquivos .md da base.
_TOPICOS = list_available_topics()
_GUIA_TOPICOS = "; ".join(f"'{t['topico']}' ({t['titulo']})" for t in _TOPICOS)


@skill(
    name="consultar_manual_e_regras",
    permissao=None,  # manual de uso: qualquer usuário do assistente pode consultar
    description=(
        "Consulta o manual oficial do IntelliData: como usar cada tela, passo a passo das operações, "
        "regras de negócio e fórmulas de cálculo, papéis e permissões de acesso. "
        f"Tópicos disponíveis: {_GUIA_TOPICOS}."
    ),
    parameters={
        "type": "object",
        "properties": {
            "topico": {
                "type": "string",
                "enum": [t["topico"] for t in _TOPICOS],
                "description": "Tópico do manual a ler.",
            },
            "termo_busca": {
                "type": "string",
                "description": "Palavra-chave opcional para trazer só as seções do tópico que a mencionam.",
            },
        },
        "required": ["topico"],
    },
    requires_db=False,
)
def consultar_manual_e_regras(topico: str, termo_busca: str | None = None) -> dict:
    conteudo = read_knowledge_document(topico)
    if not conteudo:
        return {
            "erro": f"Tópico '{topico}' não encontrado.",
            "topicos_disponiveis": [t["topico"] for t in list_available_topics()],
        }

    if termo_busca and termo_busca.strip():
        termo = termo_busca.strip().lower()
        secoes_relevantes = ["## " + s for s in conteudo.split("## ")[1:] if termo in s.lower()]
        if secoes_relevantes:
            return {
                "topico": topico,
                "termo_filtrado": termo,
                "conteudo": "\n\n".join(secoes_relevantes[:3]),
            }

    if len(conteudo) > LIMITE_CARACTERES:
        conteudo = conteudo[:LIMITE_CARACTERES] + "\n\n... [Documento truncado — use termo_busca para localizar a seção] ..."

    return {"topico": topico, "conteudo": conteudo}
