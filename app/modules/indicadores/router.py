from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.authz import AcessoUsuario
from app.core.deps import CurrentUser, get_current_access, get_tenant_session, require_permission
from app.core.permissions import Permissao
from app.modules.indicadores import service
from app.modules.indicadores.schemas import ResumoDashboard

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get("/resumo", response_model=ResumoDashboard)
def resumo_dashboard(
    data_inicio: date | None = Query(None, description="Início do período (YYYY-MM-DD)"),
    data_fim: date | None = Query(None, description="Fim do período (YYYY-MM-DD)"),
    status_venda: str | None = Query(
        None, description="Filtra só a lista de últimas vendas: 'prospecto', 'concluida' ou 'cancelada'"
    ),
    db: Session = Depends(get_tenant_session),
    acesso: AcessoUsuario = Depends(get_current_access),
    _user: CurrentUser = Depends(require_permission(Permissao.VENDAS_LER)),
):
    """Indicadores do período calculados no banco, sobre todos os registros.

    Resultado e contas a pagar exigem leitura do financeiro; estoque crítico
    exige leitura de produtos. Sem a permissão, a seção vem null.
    """
    if data_inicio and data_fim and data_inicio > data_fim:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A data inicial não pode ser posterior à data final.",
        )
    return service.montar_resumo(db, acesso, data_inicio, data_fim, status_venda)
