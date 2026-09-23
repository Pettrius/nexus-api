"""Autenticação: login, refresh, /auth/me e troca de senha.

Fluxo mais crítico do sistema e o único que não tinha teste nenhum: uma quebra
aqui tranca todos os usuários para fora.
"""
from unittest.mock import patch

import pytest
from fastapi import HTTPException

from app.core import deps, security
from app.core.security import create_access_token, decode_token
from app.modules.pessoas.models import Pessoa, Usuario
from tests.conftest import criar_funcionario

SENHA = "senha-de-teste"


@pytest.fixture
def admin(db, papeis):
    """Usuário administrador ativo, com login já válido."""
    return criar_funcionario(db, "Ana Admin", papeis["Administrador"])


def _login(cliente, email, senha=SENHA, identificador="demo"):
    return cliente.post("/auth/login", json={
        "identificador": identificador, "email": email, "senha": senha,
    })


def _auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


# ── Login ────────────────────────────────────────────────────────────────────

def test_login_valido_retorna_par_de_tokens(cliente_api, admin):
    r = _login(cliente_api, admin.email)
    assert r.status_code == 200

    corpo = r.json()
    assert corpo["token_type"] == "bearer"
    assert decode_token(corpo["access_token"])["type"] == "access"
    assert decode_token(corpo["refresh_token"])["type"] == "refresh"
    assert corpo["deve_trocar_senha"] is False


def test_token_carrega_usuario_e_tenant(cliente_api, admin, papeis):
    payload = decode_token(_login(cliente_api, admin.email).json()["access_token"])
    assert payload["sub"] == str(admin.id)
    assert payload["tenant_id"] == 1
    assert payload["role_id"] == papeis["Administrador"].id


def test_senha_errada_nao_revela_se_o_email_existe(cliente_api, admin):
    com_email_certo = _login(cliente_api, admin.email, senha="errada")
    com_email_errado = _login(cliente_api, "ninguem@teste.com")

    assert com_email_certo.status_code == com_email_errado.status_code == 401
    assert com_email_certo.json()["detail"] == com_email_errado.json()["detail"]


def test_email_e_tratado_sem_diferenciar_maiusculas(cliente_api, admin):
    assert _login(cliente_api, admin.email.upper()).status_code == 200
    assert _login(cliente_api, f"  {admin.email}  ").status_code == 200


def test_empresa_inexistente_ou_suspensa_bloqueia_o_login(cliente_api, admin, tenant, catalog_db):
    assert _login(cliente_api, admin.email, identificador="nao-existe").status_code == 401

    tenant.ativo = False
    catalog_db.commit()
    r = _login(cliente_api, admin.email)
    assert r.status_code == 401
    assert "empresa" in r.json()["detail"].lower()


def test_usuario_bloqueado_nao_entra(cliente_api, db, papeis):
    usuario = criar_funcionario(db, "Bloqueado", papeis["Vendedor"], usuario_ativo=False)
    assert _login(cliente_api, usuario.email).status_code == 401


def test_funcionario_desligado_nao_entra(cliente_api, db, papeis):
    """O cadastro da pessoa inativo barra o acesso, mesmo com login ativo."""
    usuario = criar_funcionario(db, "Desligado", papeis["Vendedor"], ativo=False)
    assert _login(cliente_api, usuario.email).status_code == 401


def test_login_registra_o_ultimo_acesso(cliente_api, db, admin):
    assert admin.ultimo_login is None
    _login(cliente_api, admin.email)
    db.expire_all()
    assert db.get(Usuario, admin.id).ultimo_login is not None


def test_senha_definida_pelo_admin_sinaliza_troca_obrigatoria(cliente_api, db, admin):
    admin.deve_trocar_senha = True
    db.commit()
    assert _login(cliente_api, admin.email).json()["deve_trocar_senha"] is True


# ── Refresh ──────────────────────────────────────────────────────────────────

def _refresh(cliente, token):
    return cliente.post("/auth/refresh", json={"refresh_token": token})


def test_refresh_emite_novo_par(cliente_api, admin):
    tokens = _login(cliente_api, admin.email).json()
    r = _refresh(cliente_api, tokens["refresh_token"])

    assert r.status_code == 200
    assert decode_token(r.json()["access_token"])["type"] == "access"


def test_refresh_recusa_access_token(cliente_api, admin):
    """Trocar um access por um par novo esticaria a sessão indefinidamente."""
    tokens = _login(cliente_api, admin.email).json()
    r = _refresh(cliente_api, tokens["access_token"])
    assert r.status_code == 401
    assert "refresh token" in r.json()["detail"].lower()


def test_refresh_recusa_token_invalido(cliente_api, admin):
    assert _refresh(cliente_api, "nao.e.um.token").status_code == 401


def test_refresh_de_usuario_bloqueado_depois_do_login(cliente_api, db, admin):
    """Bloquear o acesso precisa valer na hora, não só quando o token expirar."""
    tokens = _login(cliente_api, admin.email).json()

    admin.ativo = False
    db.commit()

    r = _refresh(cliente_api, tokens["refresh_token"])
    assert r.status_code == 401
    assert "revogado" in r.json()["detail"].lower()


def test_refresh_de_empresa_suspensa(cliente_api, admin, tenant, catalog_db):
    tokens = _login(cliente_api, admin.email).json()

    tenant.ativo = False
    catalog_db.commit()

    assert _refresh(cliente_api, tokens["refresh_token"]).status_code == 401


# ── /auth/me ─────────────────────────────────────────────────────────────────

def test_me_descreve_papel_e_permissoes(cliente_api, admin):
    tokens = _login(cliente_api, admin.email).json()
    r = cliente_api.get("/auth/me", headers=_auth(tokens["access_token"]))

    assert r.status_code == 200
    corpo = r.json()
    assert corpo["email"] == admin.email
    assert corpo["tenant_identificador"] == "demo"
    assert corpo["is_platform_admin"] is False
    assert corpo["role"]["is_admin"] is True
    assert "financeiro:ler" in corpo["permissoes"]


def test_me_de_vendedor_nao_lista_permissao_financeira(cliente_api, db, papeis):
    vendedor = criar_funcionario(db, "Bia Vendedora", papeis["Vendedor"])
    tokens = _login(cliente_api, vendedor.email).json()
    corpo = cliente_api.get("/auth/me", headers=_auth(tokens["access_token"])).json()

    assert "vendas:criar" in corpo["permissoes"]
    assert "financeiro:ler" not in corpo["permissoes"]


def test_me_sem_token(cliente_api, admin):
    assert cliente_api.get("/auth/me").status_code == 401


def test_me_com_token_de_usuario_removido(cliente_api, db, admin):
    tokens = _login(cliente_api, admin.email).json()
    pessoa_id = admin.pessoa_id
    db.delete(admin)
    db.delete(db.get(Pessoa, pessoa_id))
    db.commit()

    r = cliente_api.get("/auth/me", headers=_auth(tokens["access_token"]))
    assert r.status_code == 401


# ── Troca de senha ───────────────────────────────────────────────────────────

def _alterar(cliente, token, atual, nova):
    return cliente.post(
        "/auth/alterar-senha",
        headers=_auth(token),
        json={"senha_atual": atual, "nova_senha": nova},
    )


def test_troca_de_senha_valida(cliente_api, db, admin):
    admin.deve_trocar_senha = True
    db.commit()
    token = _login(cliente_api, admin.email).json()["access_token"]

    assert _alterar(cliente_api, token, SENHA, "novaSenhaForte1").status_code == 204

    db.expire_all()
    assert db.get(Usuario, admin.id).deve_trocar_senha is False
    assert _login(cliente_api, admin.email, senha="novaSenhaForte1").status_code == 200
    assert _login(cliente_api, admin.email, senha=SENHA).status_code == 401


def test_troca_com_senha_atual_errada(cliente_api, admin):
    token = _login(cliente_api, admin.email).json()["access_token"]
    r = _alterar(cliente_api, token, "chute", "novaSenhaForte1")
    assert r.status_code == 400
    assert "incorreta" in r.json()["detail"]


def test_nova_senha_precisa_ser_diferente(cliente_api, admin):
    token = _login(cliente_api, admin.email).json()["access_token"]
    assert _alterar(cliente_api, token, SENHA, SENHA).status_code == 400


def test_nova_senha_curta_e_recusada(cliente_api, admin):
    token = _login(cliente_api, admin.email).json()["access_token"]
    assert _alterar(cliente_api, token, SENHA, "1234").status_code == 422


def test_usuario_sem_papel_ainda_troca_a_propria_senha(cliente_api, db):
    """Sem papel ele não faz nada no sistema, mas precisa poder trocar a senha."""
    usuario = criar_funcionario(db, "Sem Papel", None)
    token = create_access_token({"sub": str(usuario.id), "tenant_id": 1, "role_id": None})
    assert _alterar(cliente_api, token, SENHA, "outraSenhaForte1").status_code == 204


# ── Testes de Criptografia, Tokens e Proteções do Core ────────────────────────


def test_criptografia_fernet_senhas_e_segredos():
    # Senhas de banco
    senha_original = "SuperSenhaMySQL#2026"
    cifrada = security.encrypt_db_password(senha_original)
    assert isinstance(cifrada, bytes)
    assert security.decrypt_db_password(cifrada) == senha_original

    # Textos de segredo (ex: API Keys)
    chave_api = "AIzaSyD-ChaveSecreta1234567890"
    cifrada_txt = security.encrypt_secret_text(chave_api)
    assert isinstance(cifrada_txt, str)
    assert security.decrypt_secret_text(cifrada_txt) == chave_api

    # String vazia
    assert security.encrypt_secret_text("") == ""
    assert security.decrypt_secret_text("") == ""

    # Fernet com chave explícita no settings
    with patch.object(security.settings, "FERNET_KEY", "u6j_ZJqN4V2M_V3P9L8Y8e5L2Q1T7W9X0Z3B4C5D6E8="):
        f = security._fernet()
        assert f is not None


def test_decode_token_invalido_ou_tipo_incorreto():
    # Token malformado / adulterado
    with pytest.raises(HTTPException) as exc1:
        deps._decode("token.totalmente.invalido")
    assert exc1.value.status_code == 401
    assert "Token inválido ou expirado" in exc1.value.detail

    # Token de tipo refresh enviado para rota que exige access
    refresh_token = security.create_refresh_token({"sub": "1", "tenant_id": 1})
    with pytest.raises(HTTPException) as exc2:
        deps._decode(refresh_token, expected_type="access")
    assert exc2.value.status_code == 401
    assert "Tipo de token inválido" in exc2.value.detail


def test_require_super_tenant_bloqueia_tenant_comum(catalog_db, tenant):
    # tenant normal criado no conftest tem is_platform_admin=False
    usuario_comum = deps.CurrentUser(id=1, tenant_id=tenant.id, role_id=1)
    with pytest.raises(HTTPException) as exc:
        deps.require_super_tenant(user=usuario_comum, catalog=catalog_db)
    assert exc.value.status_code == 403
    assert "restrito ao administrador da plataforma" in exc.value.detail

