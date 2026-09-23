"""Testes unitários para o serviço de conversas, configurações, provedores e skills do módulo de IA."""
from datetime import datetime
from decimal import Decimal
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi import HTTPException

from app.core.authz import AcessoUsuario
from app.modules.ai import config_service, conversations_service
from app.modules.ai import service as ai_service
from app.modules.ai.providers.base import ProviderTurnResult, ToolCall
from app.modules.ai.schemas import AIConfiguracaoUpdate
from app.modules.ai.skills import skill_registry
from app.modules.pessoas.models import Pessoa
from app.modules.produtos.models import Produto

ADMIN_ACESSO = AcessoUsuario(
    usuario_ativo=True,
    role_id=1,
    role_nome="Administrador",
    is_admin=True,
    permissoes=frozenset(),
)



# ── Testes de Conversations Service ──────────────────────────────────────────

def test_generate_conversation_title():
    # Curto
    assert conversations_service.generate_conversation_title("Resumo de vendas") == "Resumo de vendas"
    # Longo (> 50 chars)
    longo = "Qual foi o faturamento total da empresa no último trimestre considerando todos os descontos aplicados?"
    titulo = conversations_service.generate_conversation_title(longo)
    assert len(titulo) <= 50
    assert titulo.endswith("...")
    # Vazio / Quebras de linha
    assert conversations_service.generate_conversation_title("\n\n   ") == "Nova conversa"


def test_fluxo_completo_conversas_e_mensagens(db):
    usuario_id = 10
    outro_usuario_id = 20

    # Criar conversa
    conversa = conversations_service.create_conversation(db, usuario_id, "Análise Financeira")
    db.commit()
    db.refresh(conversa)
    assert conversa.id is not None
    assert conversa.titulo == "Análise Financeira"

    # Salvar mensagens com leve incremento temporal para garantir ordenação determinística
    m1 = conversations_service.save_message(db, conversa.id, "user", "Olá, quanto faturamos hoje?")
    m1.criado_em = datetime(2025, 1, 1, 10, 0, 0)
    m2 = conversations_service.save_message(
        db, conversa.id, "assistant", "Hoje o faturamento foi de R$ 1.500,00.", model="gemini-3.5-flash"
    )
    m2.criado_em = datetime(2025, 1, 1, 10, 0, 1)
    db.commit()
    assert m1.id is not None
    assert m2.modelo == "gemini-3.5-flash"

    # Listar conversas do usuário
    lista = conversations_service.list_user_conversations(db, usuario_id)
    assert len(lista) == 1
    assert lista[0]["total_mensagens"] == 2
    assert "R$ 1.500,00" in lista[0]["ultima_mensagem_preview"]

    # Obter histórico recente
    historico = conversations_service.get_recent_history(db, conversa.id, limit=5)
    assert len(historico) == 2
    assert historico[0]["role"] == "user"
    assert historico[1]["role"] == "assistant"

    # Touch conversa
    conversations_service.touch_conversation(db, conversa.id)

    # Renomear conversa
    renomeada = conversations_service.rename_conversation(db, conversa.id, usuario_id, "Análise do Dia")
    assert renomeada.titulo == "Análise do Dia"

    # Isolamento de usuário (outro usuário não pode acessar nem excluir)
    with pytest.raises(HTTPException) as exc:
        conversations_service.get_conversation_or_404(db, conversa.id, outro_usuario_id)
    assert exc.value.status_code == 404

    # Excluir conversa
    conversations_service.delete_conversation(db, conversa.id, usuario_id)
    assert len(conversations_service.list_user_conversations(db, usuario_id)) == 0


# ── Testes de Config Service ─────────────────────────────────────────────────

def test_mask_api_key():
    assert config_service.mask_api_key(None) == "********"
    assert config_service.mask_api_key("curta") == "********"
    chave = "AIzaSyD-1234567890abcdefghijklmnopqr"
    mascarada = config_service.mask_api_key(chave)
    assert mascarada.startswith("AIzaSyD-")
    assert mascarada.endswith("opqr")
    assert "****" in mascarada


def test_tenant_config_lifecycle(db):
    # Criação padrão
    cfg = config_service.get_or_create_tenant_config(db)
    assert cfg.id is not None
    assert cfg.provedor_padrao in ["gemini", "ollama"]

    schema = config_service.get_tenant_config_schema(db)
    assert "provedor_padrao" in schema
    assert "gemini_modelo" in schema

    # Atualização de parâmetros simples
    update_data = AIConfiguracaoUpdate(
        provedor_padrao="ollama",
        ollama_modelo="granite3.2:8b",
        gemini_modelo="gemini-3.5-flash",
    )
    res = config_service.update_tenant_config(db, update_data)
    assert res["provedor_padrao"] == "ollama"
    assert res["ollama_modelo"] == "granite3.2:8b"


def test_update_tenant_config_remover_chave(db):
    cfg = config_service.get_or_create_tenant_config(db)
    cfg.gemini_api_key_cifrada = "chave_fake_cifrada"
    db.commit()

    config_service.update_tenant_config(db, AIConfiguracaoUpdate(remover_gemini_api_key=True))
    db.expire_all()
    assert cfg.gemini_api_key_cifrada is None



def test_test_gemini_key_sucesso_e_falha():
    # Sucesso mockado
    mock_resp_ok = MagicMock()
    mock_resp_ok.status_code = 200
    mock_resp_ok.json.return_value = {
        "models": [{"name": "models/gemini-3.5-flash", "supportedGenerationMethods": ["generateContent"]}]
    }

    with patch("httpx.Client.get", return_value=mock_resp_ok):
        res_ok = config_service.test_gemini_key("AIzaSy-ChaveValidaMockada123456")
        assert res_ok["valida"] is True
        assert "gemini-3.5-flash" in res_ok["modelos_disponiveis"]

    # Falha mockada
    mock_resp_err = MagicMock()
    mock_resp_err.status_code = 400
    mock_resp_err.json.return_value = {"error": {"message": "API_KEY_INVALID"}}

    with patch("httpx.Client.get", return_value=mock_resp_err):
        res_err = config_service.test_gemini_key("chave_invalida")
        assert res_err["valida"] is False
        assert "API_KEY_INVALID" in res_err["mensagem"]

    # Exceção de rede
    with patch("httpx.Client.get", side_effect=httpx.ConnectError("Network down")):
        res_exc = config_service.test_gemini_key("chave_qualquer")
        assert res_exc["valida"] is False
        assert "Network down" in res_exc["mensagem"]


def test_test_ollama_connection_sucesso_e_erro():
    # Sucesso
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = {"models": [{"name": "granite3.2:8b"}]}

    with patch("httpx.Client.get", return_value=mock_resp):
        res = config_service.test_ollama_connection("http://localhost:11434")
        assert res["online"] is True
        assert "granite3.2:8b" in res["modelos_disponiveis"]

    # Erro de conexão
    with patch("httpx.Client.get", side_effect=httpx.ConnectError("Connection refused")):
        res_err = config_service.test_ollama_connection("http://localhost:11434")
        assert res_err["online"] is False


def test_get_available_providers(db):
    with patch("app.modules.ai.config_service.get_installed_ollama_models", return_value=["granite3.2"]):
        provedores = config_service.get_available_providers(db)
        assert "provedores" in provedores
        assert len(provedores["provedores"]) == 2
        ids = [p["id"] for p in provedores["provedores"]]
        assert "gemini" in ids
        assert "ollama" in ids


# ── Testes de Skills: Pessoas e Produtos ─────────────────────────────────────

def test_skills_pessoas_busca_e_detalhes(db):
    # Criar pessoas de teste
    c1 = Pessoa(
        nome="Carlos Silva",
        is_cliente=True,
        cpf_cnpj="111.222.333-44",
        email="carlos@exemplo.com",
        telefone="(11) 98888-7777",
        cidade="São Paulo",
        uf="SP",
        logradouro="Av Paulista",
        numero="1000",
        ativo=True,
    )
    f1 = Pessoa(
        nome="Distribuidora Beta",
        is_fornecedor=True,
        cpf_cnpj="12.345.678/0001-90",
        cidade="Campinas",
        ativo=True,
    )
    db.add_all([c1, f1])
    db.commit()

    # Buscar pessoas (todos)
    res_todos = skill_registry.execute("buscar_pessoas", db=db, arguments={"termo": "Carlos"}, acesso=ADMIN_ACESSO)
    assert res_todos["total_encontrados"] >= 1
    assert res_todos["pessoas"][0]["nome"] == "Carlos Silva"
    assert "Cliente" in res_todos["pessoas"][0]["tipos"]

    # Buscar pessoas filtrado por fornecedor
    res_forn = skill_registry.execute(
        "buscar_pessoas", db=db, arguments={"tipo": "fornecedor"}, acesso=ADMIN_ACESSO
    )
    assert any(p["nome"] == "Distribuidora Beta" for p in res_forn["pessoas"])

    # Detalhar pessoa existente
    detalhes = skill_registry.execute(
        "detalhar_pessoa", db=db, arguments={"pessoa_id": c1.id}, acesso=ADMIN_ACESSO
    )
    assert detalhes["nome"] == "Carlos Silva"
    assert "Av Paulista, 1000" in detalhes["endereco_formatado"]

    # Detalhar pessoa inexistente
    detalhes_404 = skill_registry.execute(
        "detalhar_pessoa", db=db, arguments={"pessoa_id": 99999}, acesso=ADMIN_ACESSO
    )
    assert "erro" in detalhes_404


def test_skills_produtos_consultar_estoque(db):
    p1 = Produto(
        nome="Parafuso Sextavado",
        sku="PAR-01",
        saldo_atual=Decimal("2"),
        estoque_minimo=Decimal("10"),
        preco_venda=Decimal("1.50"),
        ativo=True,
    )
    p2 = Produto(
        nome="Porca Auto-Travante",
        sku="POR-02",
        saldo_atual=Decimal("50"),
        estoque_minimo=Decimal("10"),
        preco_venda=Decimal("0.80"),
        ativo=True,
    )
    db.add_all([p1, p2])
    db.commit()

    # Busca apenas críticos
    res_criticos = skill_registry.execute(
        "consultar_estoque", db=db, arguments={"apenas_criticos": True}, acesso=ADMIN_ACESSO
    )
    assert any(p["nome"] == "Parafuso Sextavado" for p in res_criticos["produtos"])
    # O com saldo 50 não deve estar na lista de críticos
    assert not any(p["nome"] == "Porca Auto-Travante" for p in res_criticos["produtos"])

    # Busca por termo
    res_termo = skill_registry.execute(
        "consultar_estoque", db=db, arguments={"termo_busca": "Porca"}, acesso=ADMIN_ACESSO
    )
    assert len(res_termo["produtos"]) == 1
    assert res_termo["produtos"][0]["sku"] == "POR-02"

# ── Testes de Orquestração com Mock de LLM (Service) ─────────────────────────



class MockLLMProvider:
    provider_id = "gemini"
    model_name = "gemini-3.5-flash"

    def __init__(self, turns=None, stream_chunks=None):
        self.turns = turns or []
        self.stream_chunks = stream_chunks or ["Resposta ", "em ", "partes."]
        self.turn_index = 0

    def generate_turn(self, messages, tools=None):
        if self.turn_index < len(self.turns):
            res = self.turns[self.turn_index]
            self.turn_index += 1
            return res
        return ProviderTurnResult(content="Resposta padrão de teste.")

    def generate(self, messages):
        return "Resposta gerada diretamente."

    def stream(self, messages):
        yield from self.stream_chunks


def test_chat_com_assistente_com_e_sem_tool_calling(db):
    # 1. Resposta direta sem tool calls
    mock_direto = MockLLMProvider(turns=[ProviderTurnResult(content="Vendas totais: R$ 5.000,00.")])
    with patch("app.modules.ai.service.get_llm_provider", return_value=mock_direto):
        resp, prov, mod = ai_service.chat_com_assistente(
            db, ADMIN_ACESSO, prompt="Qual o total de vendas?", contexto_adicional="Tela de Dashboard"
        )
        assert resp == "Vendas totais: R$ 5.000,00."
        assert prov == "gemini"
        assert mod == "gemini-3.5-flash"

    # 2. Com Tool Calling (Turno 1 chama tool, Turno 2 conclui com resposta)
    mock_tools = MockLLMProvider(
        turns=[
            ProviderTurnResult(
                tool_calls=[ToolCall(name="consultar_manual_e_regras", arguments={})]
            ),
            ProviderTurnResult(content="De acordo com o manual da empresa, as vendas têm garantia de 90 dias."),
        ]
    )
    with patch("app.modules.ai.service.get_llm_provider", return_value=mock_tools):
        resp, prov, mod = ai_service.chat_com_assistente(
            db, ADMIN_ACESSO, prompt="Qual a política de garantia?"
        )
        assert "garantia de 90 dias" in resp


def test_processar_chat_e_streaming_completo(db):
    mock_llm = MockLLMProvider(turns=[ProviderTurnResult(content="Tudo certo com o estoque.")])
    with patch("app.modules.ai.service.get_llm_provider", return_value=mock_llm):
        # Processar chat normal
        res = ai_service.processar_chat(
            db=db,
            acesso=ADMIN_ACESSO,
            usuario_id=1,
            prompt="Verifique o estoque",
        )
        assert res["status"] == "sucesso"
        assert res["resposta"] == "Tudo certo com o estoque."
        assert res["conversa_id"] is not None

        # Processar chat em stream (SSE)
        stream_chunks = list(
            ai_service.processar_chat_stream(
                db=db,
                acesso=ADMIN_ACESSO,
                usuario_id=1,
                prompt="Outra pergunta em stream",
                conversa_id=res["conversa_id"],
            )
        )
        assert len(stream_chunks) >= 1
        # Confere que o stream entrega chunks com padrão SSE
        texto_stream = "".join(stream_chunks)
        assert "event:" in texto_stream or "data:" in texto_stream




