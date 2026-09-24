import logging

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import DataError, IntegrityError, SQLAlchemyError

from app.catalog.router import router as tenants_router
from app.core.paginacao import CABECALHO_TOTAL
from app.modules.ai.router import router as ai_router
from app.modules.auth.router import router as auth_router
from app.modules.empresa.router import router as empresa_router
from app.modules.financeiros.router import router as financeiros_router
from app.modules.indicadores.router import router as indicadores_router
from app.modules.pessoas.router import router as pessoas_router
from app.modules.produtos.router import router as produtos_router
from app.modules.vendas.router import router as vendas_router

logger = logging.getLogger(__name__)

app = FastAPI(title="API de Gestão Comercial")

# ── Configuração de CORS para o Frontend ─────────────────────────────────────
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Permite chamadas do localhost/frontend
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    # Sem isto o navegador esconde o total de registros das listagens paginadas.
    expose_headers=[CABECALHO_TOTAL],
)


# ── Exception Handlers ───────────────────────────────────────────────────────

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    errors = []
    for err in exc.errors():
        loc = " -> ".join([str(x) for x in err.get("loc", []) if str(x) != "body"])
        msg = err.get("msg", "Valor inválido")
        # ValueError levantado nos validadores chega como "Value error, <mensagem>":
        # o prefixo do Pydantic não deve aparecer para o usuário.
        msg = msg.removeprefix("Value error, ")
        errors.append(f"[{loc}]: {msg}" if loc else msg)
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "detail": "Erro de validação nos dados de entrada",
            "erros": errors,
        },
    )


@app.exception_handler(IntegrityError)
async def db_integrity_exception_handler(request: Request, exc: IntegrityError):
    # Rede de segurança: as exclusões conhecidas conferem os vínculos antes e
    # explicam o motivo (app.core.vinculos). Chegar aqui é caso não previsto —
    # o motivo técnico vai para o log, e o usuário recebe uma frase que entende.
    logger.warning("Integridade violada em %s %s: %s", request.method, request.url.path, exc.orig)
    return JSONResponse(
        status_code=status.HTTP_409_CONFLICT,
        content={
            "detail": (
                "Não foi possível concluir: este registro está ligado a outros dados do sistema "
                "(ou repete um valor que precisa ser único)."
            ),
        },
    )


@app.exception_handler(DataError)
async def db_data_exception_handler(request: Request, exc: DataError):
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={
            "detail": "Valor com formato ou tipo incompatível com o banco de dados.",
        },
    )


@app.exception_handler(SQLAlchemyError)
async def db_generic_exception_handler(request: Request, exc: SQLAlchemyError):
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content={
            "detail": "Erro ao processar a operação no banco de dados.",
        },
    )


# ── Routers ──────────────────────────────────────────────────────────────────
app.include_router(auth_router)
app.include_router(tenants_router)
app.include_router(empresa_router)
app.include_router(pessoas_router)
app.include_router(produtos_router)
app.include_router(vendas_router)
app.include_router(financeiros_router)
app.include_router(indicadores_router)
app.include_router(ai_router)


@app.get("/health")
def health():
    return {"status": "ok"}
