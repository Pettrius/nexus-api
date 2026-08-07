from pydantic import BaseModel, Field


class AIChatRequest(BaseModel):
    prompt: str = Field(..., description="Pergunta ou instrução para o assistente comercial")
    contexto_adicional: str | None = Field(None, description="Contexto adicional opcional enviado pelo cliente/frontend")


class AIChatResponse(BaseModel):
    resposta: str
    modelo: str
    status: str = "sucesso"


class AnaliseVendasResponse(BaseModel):
    resumo_executivo: str
    analise_detalhada: str
    modelo: str
    data_geracao: str


class SugestaoEstoqueItem(BaseModel):
    produto_id: int
    produto_nome: str
    saldo_atual: float
    estoque_minimo: float
    status_critico: bool
    sugestao_ia: str


class SugestaoEstoqueResponse(BaseModel):
    itens_analisados: int
    itens_criticos: list[SugestaoEstoqueItem]
    parecer_geral_ia: str
    modelo: str
