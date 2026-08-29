"""Base de Conhecimento Estruturada para o Agente de Inteligência Artificial NEXUS."""
from pathlib import Path

KNOWLEDGE_ROOT = Path(__file__).parent.resolve()


def get_knowledge_categories() -> list[str]:
    """Retorna as categorias de documentos disponíveis no repositório de conhecimento."""
    categories = []
    for item in KNOWLEDGE_ROOT.iterdir():
        if item.is_dir() and not item.name.startswith("__"):
            categories.append(item.name)
    return sorted(categories)


def list_available_topics() -> dict[str, list[str]]:
    """Lista todas as categorias e tópicos (arquivos markdown) disponíveis."""
    topics = {}
    for cat_dir in KNOWLEDGE_ROOT.iterdir():
        if cat_dir.is_dir() and not cat_dir.name.startswith("__"):
            topics[cat_dir.name] = [
                f.stem for f in cat_dir.glob("*.md")
            ]
    return topics


def read_knowledge_document(category: str | None = None, topic: str | None = None, categoria: str | None = None, topico: str | None = None) -> str | None:
    """Lê o conteúdo de um arquivo de conhecimento Markdown específico."""
    cat = category or categoria
    top = topic or topico
    if not cat or not top:
        return None
    clean_cat = cat.strip().lower()
    clean_topic = top.strip().lower().replace(".md", "")
    target = KNOWLEDGE_ROOT / clean_cat / f"{clean_topic}.md"
    if target.exists() and target.is_file():
        return target.read_text(encoding="utf-8")
    return None
