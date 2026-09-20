"""Base de conhecimento do assistente IntelliData AI.

Cada arquivo `.md` sob esta pasta (em qualquer subpasta) é um tópico, identificado
pelo nome do arquivo sem extensão. Basta criar um `.md` novo para o assistente
passar a enxergá-lo — não há lista fixa para manter.
"""
from pathlib import Path

KNOWLEDGE_ROOT = Path(__file__).parent.resolve()


def _documentos() -> dict[str, Path]:
    """Mapa tópico → arquivo. Só contém arquivos que existem sob KNOWLEDGE_ROOT."""
    return {arquivo.stem.lower(): arquivo for arquivo in sorted(KNOWLEDGE_ROOT.rglob("*.md"))}


def _titulo(arquivo: Path) -> str:
    """Primeiro título `# ...` do documento, usado para o assistente escolher o tópico."""
    for linha in arquivo.read_text(encoding="utf-8").splitlines():
        if linha.startswith("# "):
            return linha[2:].strip()
    return arquivo.stem


def list_available_topics() -> list[dict[str, str]]:
    return [{"topico": topico, "titulo": _titulo(arquivo)} for topico, arquivo in _documentos().items()]


def read_knowledge_document(topico: str) -> str | None:
    """Lê um tópico pelo nome.

    A busca é feita no mapa de arquivos existentes, nunca montando um caminho a
    partir do texto recebido — o nome vem do modelo de IA e não é confiável
    (ex.: "../../config").
    """
    arquivo = _documentos().get(topico.strip().lower().removesuffix(".md"))
    return arquivo.read_text(encoding="utf-8") if arquivo else None
