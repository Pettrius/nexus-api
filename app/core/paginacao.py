"""Paginação das listagens.

As telas precisam saber quantos registros existem ao todo para desenhar o
paginador. Esse número viaja no cabeçalho `X-Total-Count`, e não dentro do
corpo, para que a resposta continue sendo a lista dos registros — quem já
consome esses endpoints não precisa mudar nada.
"""
from fastapi import Response
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

CABECALHO_TOTAL = "X-Total-Count"


def contar(db: Session, consulta: Select) -> int:
    """Quantas linhas a consulta devolveria sem o recorte de página."""
    # order_by(None): ORDER BY dentro de um COUNT é peso morto (e erro no MySQL
    # quando a coluna ordenada não está no SELECT).
    return db.scalar(select(func.count()).select_from(consulta.order_by(None).subquery())) or 0


def pagina(db: Session, consulta: Select, resposta: Response, skip: int, limit: int) -> list:
    """Devolve o recorte pedido e publica o total no cabeçalho."""
    resposta.headers[CABECALHO_TOTAL] = str(contar(db, consulta))
    return list(db.scalars(consulta.offset(skip).limit(limit)).all())
