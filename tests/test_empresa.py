"""Cadastro da empresa: validação, normalização e permissão de edição."""
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.deps import CurrentUser, get_current_user, get_tenant_session
from app.main import app
from app.modules.empresa import service as empresa_service
from app.modules.empresa.models import Empresa
from app.modules.empresa.schemas import EmpresaCreate, EmpresaUpdate
from tests.conftest import TENANT_ID_TESTE, criar_funcionario

CNPJ_VALIDO = "11.222.333/0001-81"


def test_normaliza_documentos_para_apenas_digitos():
    dados = EmpresaUpdate(
        cnpj=CNPJ_VALIDO, telefone="(35) 99713-8470", cep="37500-000", estado="mg"
    )
    assert dados.cnpj == "11222333000181"
    assert dados.telefone == "35997138470"
    assert dados.cep == "37500000"
    assert dados.estado == "MG"


@pytest.mark.parametrize("campo,valor", [
    ("cnpj", "11.222.333/0001-00"),   # dígito verificador errado
    ("cnpj", "123.456.789-09"),       # CPF não é CNPJ
    ("telefone", "1234"),
    ("cep", "123"),
    ("estado", "São Paulo"),
    ("email", "sem-arroba"),
    ("nome", "   "),
])
def test_rejeita_valores_invalidos(campo, valor):
    with pytest.raises(ValidationError):
        EmpresaUpdate(**{campo: valor})


def test_string_vazia_limpa_o_campo():
    """Apagar um campo na tela envia "" — isso deve virar NULL, não erro."""
    dados = EmpresaUpdate(cnpj="", telefone="", complemento="  ")
    assert dados.cnpj is None and dados.telefone is None and dados.complemento is None


@pytest.fixture
def empresa(db):
    registro = Empresa(nome="Loja Teste")
    db.add(registro)
    db.commit()
    return registro


def _cliente(db, usuario, role):
    app.dependency_overrides[get_tenant_session] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(
        id=usuario.id, tenant_id=TENANT_ID_TESTE, role_id=role.id
    )
    return TestClient(app, raise_server_exceptions=False)


def test_admin_atualiza_o_cadastro(db, papeis, empresa):
    admin = criar_funcionario(db, "Admin", papeis["Administrador"])
    try:
        r = _cliente(db, admin, papeis["Administrador"]).put("/empresa/", json={
            "nome": "Loja Nova", "razao_social": "Loja Nova LTDA", "cnpj": CNPJ_VALIDO,
            "cep": "37500-000", "logradouro": "Rua A", "numero": "10",
            "bairro": "Centro", "cidade": "Itajubá", "estado": "MG",
        })
        assert r.status_code == 200, r.text
        corpo = r.json()
        assert corpo["cnpj"] == "11222333000181"
        assert corpo["numero"] == "10" and corpo["bairro"] == "Centro"
    finally:
        app.dependency_overrides.clear()


def test_vendedor_nao_edita_a_empresa(db, papeis, empresa):
    vendedor = criar_funcionario(db, "Vendedor", papeis["Vendedor"])
    try:
        client = _cliente(db, vendedor, papeis["Vendedor"])
        assert client.get("/empresa/").status_code == 200
        assert client.put("/empresa/", json={"nome": "Hackeada"}).status_code == 403
    finally:
        app.dependency_overrides.clear()


def test_nao_existe_rota_para_excluir_a_empresa(db, papeis, empresa):
    admin = criar_funcionario(db, "Admin", papeis["Administrador"])
    try:
        assert _cliente(db, admin, papeis["Administrador"]).delete("/empresa/").status_code == 405
    finally:
        app.dependency_overrides.clear()


def test_empresa_service_crud(db):
    assert empresa_service.get_empresa(db) is None
    criada = empresa_service.create_empresa(
        db, EmpresaCreate(nome="Empresa Matriz", cnpj=CNPJ_VALIDO)
    )
    assert criada.id is not None
    assert criada.nome == "Empresa Matriz"

    obtida = empresa_service.get_empresa(db)
    assert obtida is not None
    assert obtida.id == criada.id

    por_id = empresa_service.get_empresa_by_id(db, criada.id)
    assert por_id is not None
    assert por_id.nome == "Empresa Matriz"

    atualizada = empresa_service.update_empresa(
        db, criada, EmpresaUpdate(nome="Empresa Filial 1")
    )
    assert atualizada.nome == "Empresa Filial 1"

