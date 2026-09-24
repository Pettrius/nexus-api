"""Exclusão de cadastros que o histórico ainda usa.

Em vez de tentar apagar e traduzir o erro do banco — que só diz "violação de
integridade", sem contar onde o registro é usado —, cada exclusão conta antes
os vínculos que a impedem e explica ao usuário o motivo.
"""
from fastapi import HTTPException, status

# (quantidade, forma no singular, forma no plural)
Vinculo = tuple[int, str, str]


def _contagem(quantidade: int, singular: str, plural: str) -> str:
    return f"{quantidade} {singular if quantidade == 1 else plural}"


def impedir_exclusao_se_vinculado(nome: str, vinculos: list[Vinculo], motivo: str) -> None:
    """Levanta 409 listando onde o cadastro aparece; não faz nada se não aparece em lugar nenhum.

    Ex.: 'Não é possível excluir "Caneta Azul": aparece em 12 vendas e 1 título
    financeiro. As vendas precisam continuar mostrando o que foi vendido.'
    """
    usados = [_contagem(q, singular, plural) for q, singular, plural in vinculos if q]
    if not usados:
        return

    lista = usados[0] if len(usados) == 1 else f"{', '.join(usados[:-1])} e {usados[-1]}"
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=f'Não é possível excluir "{nome}": aparece em {lista}. {motivo}',
    )
