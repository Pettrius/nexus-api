from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    role: Literal["user", "assistant", "system"]
    content: str


class AIMensagemResponse(BaseModel):
    id: int
    conversa_id: int
    role: Literal["user", "assistant", "system"]
    conteudo: str
    modelo: str | None = None
    criado_em: datetime

    model_config = {"from_attributes": True}


class AIConversaResumoResponse(BaseModel):
    id: int
    titulo: str
    criado_em: datetime
    atualizado_em: datetime
    total_mensagens: int = 0
    ultima_mensagem_preview: str | None = None

    model_config = {"from_attributes": True}


class AIConversaDetalheResponse(BaseModel):
    id: int
    usuario_id: int
    titulo: str
    criado_em: datetime
    atualizado_em: datetime
    mensagens: list[AIMensagemResponse] = []

    model_config = {"from_attributes": True}


class AIConversaUpdate(BaseModel):
    titulo: str = Field(..., min_length=1, max_length=200, description="Novo título da conversa")


class ProvedorItem(BaseModel):
    id: Literal["gemini", "ollama"]
    nome: str
    descricao: str
    disponivel: bool
    icone: str
    modelos: list[str]
    modelo_padrao: str


class ProvedoresResponse(BaseModel):
    provedor_padrao: Literal["gemini", "ollama"]
    provedores: list[ProvedorItem]


class AIConfiguracaoResponse(BaseModel):
    provedor_padrao: Literal["gemini", "ollama"]
    gemini_api_key_configurada: bool
    gemini_api_key_mascarada: str | None = None
    gemini_modelo: str
    ollama_modelo: str
    ollama_base_url: str | None = None
    origem_chave_gemini: Literal["tenant", "servidor", "nenhuma"]
    atualizado_em: datetime | None = None


class AIConfiguracaoUpdate(BaseModel):
    provedor_padrao: Literal["gemini", "ollama"] | None = Field(None, description="Provedor padrão de IA do tenant")
    gemini_api_key: str | None = Field(None, description="Nova chave da API do Google Gemini para cadastrar/atualizar")
    remover_gemini_api_key: bool = Field(False, description="Se True, remove a chave configurada no tenant")
    gemini_modelo: str | None = Field(None, description="Modelo padrão do Gemini")
    ollama_modelo: str | None = Field(None, description="Modelo padrão do Ollama")
    ollama_base_url: str | None = Field(None, description="URL do servidor Ollama (ex: http://localhost:11434 ou IP na rede local)")


class TestarChaveRequest(BaseModel):
    gemini_api_key: str = Field(..., min_length=5, description="Chave de API do Google Gemini a ser validada")


class TestarChaveResponse(BaseModel):
    valida: bool
    mensagem: str
    modelos_disponiveis: list[str] = []


class AIChatRequest(BaseModel):
    prompt: str = Field(..., description="Pergunta ou instrução para o assistente comercial")
    conversa_id: int | None = Field(None, description="ID da conversa existente ou None para criar nova conversa automaticamente")
    contexto_adicional: str | None = Field(None, description="Contexto adicional opcional enviado pelo cliente/frontend")
    historico: list[ChatMessage] | None = Field(None, description="Histórico manual opcional (caso não utilize persistência por conversa_id)")
    provedor: Literal["gemini", "ollama"] | None = Field(None, description="Provedor de IA ('gemini' ou 'ollama'). Se nulo, utiliza o padrão do sistema.")
    modelo: str | None = Field(None, description="Modelo específico opcional (ex: 'gemini-flash-latest', 'granite3.2')")


class AIChatResponse(BaseModel):
    resposta: str
    modelo: str
    provedor: str = "gemini"
    status: str = "sucesso"
    conversa_id: int | None = None
    titulo: str | None = None
    mensagem_usuario_id: int | None = None
    mensagem_assistente_id: int | None = None


class AnaliseVendasResponse(BaseModel):
    resumo_executivo: str
    analise_detalhada: str
    modelo: str
    provedor: str = "gemini"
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
    provedor: str = "gemini"


class TestarOllamaRequest(BaseModel):
    ollama_base_url: str | None = Field(None, description="URL do servidor Ollama a ser testada (ex: http://localhost:11434 ou IP na rede)")


class TestarOllamaResponse(BaseModel):
    online: bool
    mensagem: str
    modelos_disponiveis: list[str] = []
