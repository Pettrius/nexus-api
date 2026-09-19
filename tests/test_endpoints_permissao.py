"""Matriz papel × endpoint: confere que a autorização está ligada nos routers.

Substitui apenas a identidade e a sessão do tenant; a checagem de permissão
executada é a real (`require_permission` → `get_current_access`).
"""
import pytest
from fastapi.testclient import TestClient

from app.core.deps import CurrentUser, get_current_user, get_tenant_session
from app.main import app
from tests.conftest import TENANT_ID_TESTE, criar_funcionario


@pytest.fixture
def cliente(db, papeis):
    """Devolve uma função que autentica como um papel e retorna o TestClient."""
    def logar_como(nome_papel: str | None):
        role = papeis[nome_papel] if nome_papel else None
        usuario = criar_funcionario(db, f"Teste {nome_papel or 'sem papel'}", role)
        app.dependency_overrides[get_tenant_session] = lambda: db
        app.dependency_overrides[get_current_user] = lambda: CurrentUser(
            id=usuario.id, tenant_id=TENANT_ID_TESTE, role_id=role.id if role else None
        )
        return TestClient(app, raise_server_exceptions=False)

    yield logar_como
    app.dependency_overrides.clear()


# (papel, método, rota, status esperado)
MATRIZ = [
    # Administrador passa em tudo
    ("Administrador", "GET", "/vendas/", 200),
    ("Administrador", "GET", "/permissoes", 200),
    ("Administrador", "GET", "/usuarios", 200),
    ("Administrador", "GET", "/roles", 200),
    # Vendedor: vende e consulta produtos, mas não toca em financeiro nem em acessos
    ("Vendedor", "GET", "/vendas/", 200),
    ("Vendedor", "GET", "/produtos", 200),
    ("Vendedor", "GET", "/titulos", 403),
    ("Vendedor", "GET", "/permissoes", 403),
    ("Vendedor", "GET", "/usuarios", 403),
    ("Vendedor", "DELETE", "/produtos/1", 403),
    # Caixa: mais restrito ainda
    ("Caixa", "GET", "/vendas/", 200),
    ("Caixa", "GET", "/titulos", 403),
    ("Caixa", "GET", "/pessoas", 200),
    ("Caixa", "DELETE", "/pessoas/1", 403),
    # Sem papel: nega tudo
    (None, "GET", "/vendas/", 403),
    (None, "GET", "/produtos", 403),
    (None, "GET", "/empresa/", 403),
]


@pytest.mark.parametrize("papel,metodo,rota,esperado", MATRIZ)
def test_matriz_papel_endpoint(cliente, papel, metodo, rota, esperado):
    client = cliente(papel)
    resposta = client.request(metodo, rota)
    assert resposta.status_code == esperado, (
        f"{papel or 'sem papel'} {metodo} {rota}: "
        f"esperado {esperado}, veio {resposta.status_code} ({resposta.text[:200]})"
    )


def test_usuario_bloqueado_recebe_401(db, papeis):
    usuario = criar_funcionario(db, "Bloqueado", papeis["Administrador"], usuario_ativo=False)
    app.dependency_overrides[get_tenant_session] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(
        id=usuario.id, tenant_id=TENANT_ID_TESTE, role_id=papeis["Administrador"].id
    )
    try:
        resposta = TestClient(app, raise_server_exceptions=False).get("/vendas/")
        assert resposta.status_code == 401
    finally:
        app.dependency_overrides.clear()


def _logar_usuario(db, usuario, role):
    app.dependency_overrides[get_tenant_session] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(
        id=usuario.id, tenant_id=TENANT_ID_TESTE, role_id=role.id
    )
    return TestClient(app, raise_server_exceptions=False)


def test_vendedor_nao_troca_o_proprio_papel(db, papeis):
    """Caso real: o vendedor abria o próprio cadastro e tentava se promover."""
    vendedor = criar_funcionario(db, "Vendedor Esperto", papeis["Vendedor"])
    client = _logar_usuario(db, vendedor, papeis["Vendedor"])
    try:
        for alvo in ("Administrador", "Caixa"):
            r = client.put(f"/pessoas/{vendedor.pessoa_id}", json={
                "nome": "Vendedor Esperto", "is_funcionario": True, "role_id": papeis[alvo].id,
            })
            assert r.status_code == 403, f"conseguiu virar {alvo}"
    finally:
        app.dependency_overrides.clear()


def test_vendedor_edita_dados_sem_mexer_no_papel(db, papeis):
    """O formulário reenvia o role_id atual: isso não pode ser tratado como troca."""
    vendedor = criar_funcionario(db, "Vendedor Esperto", papeis["Vendedor"])
    client = _logar_usuario(db, vendedor, papeis["Vendedor"])
    try:
        r = client.put(f"/pessoas/{vendedor.pessoa_id}", json={
            "nome": "Vendedor Renomeado", "is_funcionario": True, "role_id": papeis["Vendedor"].id,
        })
        assert r.status_code == 200, r.text
        assert r.json()["nome"] == "Vendedor Renomeado"
    finally:
        app.dependency_overrides.clear()


def test_vendedor_nao_cadastra_pessoa_ja_com_papel(db, papeis):
    vendedor = criar_funcionario(db, "Vendedor Esperto", papeis["Vendedor"])
    client = _logar_usuario(db, vendedor, papeis["Vendedor"])
    try:
        r = client.post("/pessoas", json={
            "nome": "Comparsa", "is_funcionario": True, "role_id": papeis["Administrador"].id,
        })
        assert r.status_code == 403
    finally:
        app.dependency_overrides.clear()


def test_admin_define_papel_normalmente(db, papeis):
    admin = criar_funcionario(db, "Chefe", papeis["Administrador"])
    outro = criar_funcionario(db, "Funcionario", papeis["Caixa"])
    client = _logar_usuario(db, admin, papeis["Administrador"])
    try:
        r = client.put(f"/pessoas/{outro.pessoa_id}", json={
            "nome": "Funcionario", "is_funcionario": True, "role_id": papeis["Vendedor"].id,
        })
        assert r.status_code == 200, r.text
        assert r.json()["role_id"] == papeis["Vendedor"].id
    finally:
        app.dependency_overrides.clear()


def test_catalogo_de_permissoes_vem_agrupado(cliente):
    resposta = cliente("Administrador").get("/permissoes")
    assert resposta.status_code == 200

    grupos = resposta.json()
    nomes = [g["grupo"] for g in grupos]
    assert "Vendas" in nomes and "Administração" in nomes
    # Ordem definida em ORDEM_GRUPOS: Vendas primeiro, Administração por último
    assert nomes[0] == "Vendas"
    assert nomes[-1] == "Administração"

    chaves = {p["chave"] for g in grupos for p in g["permissoes"]}
    assert "vendas:cancelar" in chaves
    assert all(p["rotulo"] for g in grupos for p in g["permissoes"])
