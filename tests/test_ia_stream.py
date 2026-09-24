"""Contrato do stream do chat (SSE).

Cinco eventos: init, tool_call, chunk, done e error. Erro é sempre e só um
evento `error`, e é o último. Antes:

- o front engolia o evento de erro, e o backend compensava mandando o aviso
  também como texto da resposta e um `done` falso — o erro aparecia como se
  fosse a resposta da IA;
- os provedores devolviam erro como texto ("[Não foi possível…]"), detectado
  depois com startswith;
- erro antes do primeiro evento (conversa inexistente, IA sem chave) saía
  depois do 200 já enviado: o navegador recebia um corpo vazio.
"""
import json
from unittest.mock import patch

import httpx
import pytest
from fastapi import HTTPException

from app.core.authz import AcessoUsuario
from app.modules.ai import service as ai_service
from app.modules.ai.models import AIConversa, AIMensagem
from app.modules.ai.providers.base import ProviderTurnResult
from app.modules.ai.providers.gemini import GeminiProvider
from app.modules.ai.providers.ollama import OllamaProvider
from tests.conftest import criar_funcionario

ADMIN = AcessoUsuario(
    usuario_ativo=True, role_id=1, role_nome="Administrador", is_admin=True, permissoes=frozenset()
)


class LLMFalso:
    """Provedor controlável: `trechos` é o que o stream devolve; uma exceção na
    lista é levantada naquele ponto, como uma falha no meio da transmissão."""

    provider_id = "gemini"
    model_name = "modelo-de-teste"

    def __init__(self, trechos=(), resposta_direta=None):
        self.trechos = list(trechos)
        self.resposta_direta = resposta_direta

    def generate_turn(self, messages, tools=None):
        return ProviderTurnResult(content=self.resposta_direta)

    def generate(self, messages):
        return self.resposta_direta or ""

    def stream(self, messages):
        for trecho in self.trechos:
            if isinstance(trecho, Exception):
                raise trecho
            yield trecho


def _eventos(db, llm, **kwargs):
    with patch("app.modules.ai.service.get_llm_provider", return_value=llm):
        linhas = list(ai_service.processar_chat_stream(db=db, acesso=ADMIN, usuario_id=1,
                                                       prompt="Como estão as vendas?", **kwargs))
    return [json.loads(linha.removeprefix("data: ")) for linha in linhas]


def _tipos(eventos):
    return [e["type"] for e in eventos]


# ── Sucesso ──────────────────────────────────────────────────────────────────

def test_resposta_completa_segue_init_chunks_done(db):
    eventos = _eventos(db, LLMFalso(trechos=["Vendas ", "em alta."]))

    assert _tipos(eventos) == ["init", "chunk", "chunk", "done"]
    assert eventos[0]["conversa_id"] == eventos[-1]["conversa_id"]
    salva = db.get(AIMensagem, eventos[-1]["mensagem_assistente_id"])
    assert salva.conteudo == "Vendas em alta."


def test_resposta_sem_ferramenta_sai_num_chunk_so(db):
    eventos = _eventos(db, LLMFalso(resposta_direta="Tudo certo."))

    assert _tipos(eventos) == ["init", "chunk", "done"]
    assert eventos[1]["delta"] == "Tudo certo."


# ── Erro durante a transmissão ───────────────────────────────────────────────

def test_erro_do_provedor_vira_um_unico_evento_de_erro(db):
    falha = HTTPException(503, "Não foi possível conectar ao Ollama em http://localhost:11434.")

    eventos = _eventos(db, LLMFalso(trechos=[falha]))

    assert _tipos(eventos) == ["init", "error"]  # sem chunk com o aviso, sem done falso
    assert eventos[-1]["erro"] == falha.detail
    assert eventos[-1]["conversa_id"] == eventos[0]["conversa_id"]


def test_falha_no_meio_mantem_o_que_chegou_e_termina_em_erro(db):
    falha = HTTPException(502, "A conexão caiu no meio da resposta.")

    eventos = _eventos(db, LLMFalso(trechos=["Começo da ", falha]))

    assert _tipos(eventos) == ["init", "chunk", "error"]


def test_resposta_que_falhou_nao_e_salva_como_resposta_da_ia(db):
    eventos = _eventos(db, LLMFalso(trechos=[HTTPException(503, "fora do ar")]))
    db.rollback()  # o que não foi gravado de verdade some aqui, como no fim da requisição

    conversa_id = eventos[0]["conversa_id"]
    papeis = [m.role for m in db.query(AIMensagem).filter_by(conversa_id=conversa_id).all()]
    assert papeis == ["user"]  # a pergunta fica; o aviso de erro não vira resposta


def test_conversa_anunciada_no_init_existe_mesmo_se_a_resposta_falhar(db):
    """O front passa a usar esse id na próxima mensagem. Antes a conversa só era
    gravada junto com a resposta: num erro, sumia, e a próxima pergunta dava 404."""
    eventos = _eventos(db, LLMFalso(trechos=[HTTPException(503, "fora do ar")]))
    db.rollback()

    assert db.get(AIConversa, eventos[0]["conversa_id"]) is not None

    seguinte = _eventos(db, LLMFalso(trechos=["Agora foi."]), conversa_id=eventos[0]["conversa_id"])
    assert _tipos(seguinte) == ["init", "chunk", "done"]


def test_excecao_inesperada_nao_vaza_detalhe_interno(db):
    eventos = _eventos(db, LLMFalso(trechos=[RuntimeError("SELECT * FROM usuarios -- senha")]))

    assert eventos[-1]["type"] == "error"
    assert "SELECT" not in eventos[-1]["erro"]
    assert eventos[-1]["erro"] == ai_service.MENSAGEM_ERRO_INESPERADO


def test_modelo_sem_resposta_e_erro_e_nao_texto_inventado(db):
    """Antes virava "Não foi possível gerar uma resposta textual." salvo como resposta."""
    eventos = _eventos(db, LLMFalso(trechos=[]))

    assert _tipos(eventos) == ["init", "error"]
    assert "não devolveu nenhuma resposta" in eventos[-1]["erro"]


# ── Erro antes de a resposta começar ─────────────────────────────────────────

def test_conversa_inexistente_falha_antes_do_primeiro_evento(db):
    with pytest.raises(HTTPException) as erro:
        _eventos(db, LLMFalso(trechos=["x"]), conversa_id=999)

    assert erro.value.status_code == 404


def test_ia_indisponivel_nao_deixa_conversa_orfa(db):
    """O provedor é resolvido antes de gravar: a falha não deixa pergunta sem resposta no banco."""
    sem_chave = HTTPException(400, "Chave de API do Google Gemini não configurada ou inválida.")

    with (
        patch("app.modules.ai.service.get_llm_provider", side_effect=sem_chave),
        pytest.raises(HTTPException),
    ):
        ai_service.processar_chat_stream(db=db, acesso=ADMIN, usuario_id=1, prompt="Oi")

    assert db.query(AIConversa).count() == 0
    assert db.query(AIMensagem).count() == 0


def test_endpoint_devolve_404_de_verdade_e_nao_200_vazio(cliente_api, db, papeis):
    usuario = criar_funcionario(db, "Ana", papeis["Administrador"])
    token = cliente_api.post("/auth/login", json={
        "identificador": "demo", "email": usuario.email, "senha": "senha-de-teste",
    }).json()["access_token"]

    resposta = cliente_api.post(
        "/ai/chat/stream",
        json={"prompt": "oi", "conversa_id": 999},
        headers={"Authorization": f"Bearer {token}"},
    )

    assert resposta.status_code == 404
    assert "detail" in resposta.json()


# ── Provedores: erro sobe como exceção, nunca como texto ─────────────────────

class _CorpoQueCai(httpx.SyncByteStream):
    """Entrega um pedaço de resposta SSE e derruba a conexão em seguida."""

    def __iter__(self):
        yield b'data: {"candidates": [{"content": {"parts": [{"text": "Metade da "}]}}]}\n\n'
        raise httpx.ReadError("conexão encerrada pelo servidor")


def _usar_transporte(monkeypatch, handler):
    cliente_real = httpx.Client
    monkeypatch.setattr(
        httpx, "Client", lambda **kw: cliente_real(transport=httpx.MockTransport(handler), **kw)
    )


def test_gemini_nao_repete_o_texto_quando_cai_no_meio(monkeypatch):
    """Antes a falha no meio fazia o próximo modelo recomeçar do zero, e o
    usuário recebia o começo da resposta duas vezes."""
    chamadas = []

    def handler(request):
        chamadas.append(str(request.url))
        return httpx.Response(200, stream=_CorpoQueCai())

    _usar_transporte(monkeypatch, handler)
    recebido = []

    with pytest.raises(HTTPException) as erro:
        for trecho in GeminiProvider(api_key="chave-de-teste").stream([{"role": "user", "content": "oi"}]):
            recebido.append(trecho)

    assert recebido == ["Metade da "]
    assert len(chamadas) == 1  # não tentou outro modelo
    assert erro.value.status_code == 502


def test_ollama_fora_do_ar_levanta_erro_em_vez_de_escrever_na_resposta(monkeypatch):
    def handler(request):
        raise httpx.ConnectError("connection refused")

    _usar_transporte(monkeypatch, handler)

    with pytest.raises(HTTPException) as erro:
        list(OllamaProvider(base_url="http://localhost:11434", model_name="granite").stream(
            [{"role": "user", "content": "oi"}]
        ))

    assert "Não foi possível conectar ao Ollama" in erro.value.detail


def test_ollama_modelo_nao_instalado_no_stream_tem_a_mesma_mensagem_do_turno(monkeypatch):
    _usar_transporte(monkeypatch, lambda request: httpx.Response(404, json={"error": "model not found"}))

    with pytest.raises(HTTPException) as erro:
        list(OllamaProvider(base_url="http://localhost:11434", model_name="granite").stream(
            [{"role": "user", "content": "oi"}]
        ))

    assert "não encontrado no Ollama" in erro.value.detail
