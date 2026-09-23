"""Testes unitários para a camada de serviços de Pessoas e Usuários.

Focado estritamente em regras de negócio: validações de duplicidade de CPF/CNPJ,
proteção contra bloqueio/exclusão do último administrador da empresa e ciclo
de vida de credenciais de funcionários.
"""
import pytest
from fastapi import HTTPException

from app.modules.pessoas import service as pessoas_service
from app.modules.pessoas.models import Pessoa, Usuario
from app.modules.pessoas.schemas import (
    PessoaCreate,
    PessoaUpdate,
    UsuarioCreate,
    UsuarioUpdate,
)


@pytest.fixture
def admin_pessoa(db, papeis):
    """Cria uma pessoa e usuário com papel Administrador."""
    role = papeis["Administrador"]
    pessoa = Pessoa(nome="Carlos Admin", is_funcionario=True, role_id=role.id, ativo=True)
    db.add(pessoa)
    db.flush()
    usuario = Usuario(pessoa_id=pessoa.id, email="admin@empresa.com", senha_hash="hash1", ativo=True)
    db.add(usuario)
    db.commit()
    db.refresh(pessoa)
    db.refresh(usuario)
    return pessoa, usuario


# ── Regras de Negócio: Cadastro e Atualização de Pessoa ──────────────────────

def test_criar_pessoa_cpf_duplicado_lanca_400(db):
    # Usando CPF válido oficial para passar pelo validador
    cpf_valido = "52998224725"
    pessoas_service.create_pessoa(db, PessoaCreate(nome="João Silva", cpf_cnpj=cpf_valido))
    with pytest.raises(HTTPException) as exc:
        pessoas_service.create_pessoa(db, PessoaCreate(nome="Outro João", cpf_cnpj=cpf_valido))
    assert exc.value.status_code == 400
    assert "já está cadastrado" in exc.value.detail


def test_atualizar_pessoa_cpf_duplicado_lanca_400(db):
    doc1 = "52998224725"
    doc2 = "11222333000181"
    pessoas_service.create_pessoa(db, PessoaCreate(nome="Cliente 1", cpf_cnpj=doc1))
    p2 = pessoas_service.create_pessoa(db, PessoaCreate(nome="Cliente 2", cpf_cnpj=doc2))
    with pytest.raises(HTTPException) as exc:
        pessoas_service.update_pessoa(db, p2, PessoaUpdate(cpf_cnpj=doc1))
    assert exc.value.status_code == 400


def test_busca_pessoas_com_e_sem_mascara(db):
    cpf_valido = "529.982.247-25"
    pessoas_service.create_pessoa(
        db, PessoaCreate(nome="Marcos Pontes", cpf_cnpj=cpf_valido, telefone="11999998888")
    )
    # Busca com máscara de CPF
    res1 = pessoas_service.list_pessoas(db, busca="529.982.247-25")
    assert len(res1) == 1
    assert res1[0].nome == "Marcos Pontes"

    # Busca com máscara de telefone
    res2 = pessoas_service.list_pessoas(db, busca="(11) 99999-8888")
    assert len(res2) == 1


# ── Regra Crítica de Segurança: Trava do Último Administrador ────────────────

def test_desativar_ultimo_admin_lanca_409(db, admin_pessoa):
    pessoa, _ = admin_pessoa
    with pytest.raises(HTTPException) as exc:
        pessoas_service.update_pessoa(db, pessoa, PessoaUpdate(ativo=False))
    assert exc.value.status_code == 409
    assert "única pessoa com acesso de administrador" in exc.value.detail


def test_rebaixar_papel_do_ultimo_admin_lanca_409(db, admin_pessoa, papeis):
    pessoa, _ = admin_pessoa
    vendedor_role = papeis["Vendedor"]
    with pytest.raises(HTTPException) as exc:
        pessoas_service.update_pessoa(db, pessoa, PessoaUpdate(role_id=vendedor_role.id))
    assert exc.value.status_code == 409
    assert "única pessoa com acesso de administrador" in exc.value.detail


def test_excluir_ultimo_admin_lanca_409(db, admin_pessoa):
    pessoa, _ = admin_pessoa
    with pytest.raises(HTTPException) as exc:
        pessoas_service.delete_pessoa(db, pessoa)
    assert exc.value.status_code == 409
    assert "única pessoa com acesso de administrador" in exc.value.detail


def test_bloquear_usuario_do_ultimo_admin_lanca_409(db, admin_pessoa):
    _, usuario = admin_pessoa
    with pytest.raises(HTTPException) as exc:
        pessoas_service.update_usuario(db, usuario, UsuarioUpdate(ativo=False))
    assert exc.value.status_code == 409
    assert "única pessoa com acesso de administrador" in exc.value.detail


def test_excluir_usuario_do_ultimo_admin_lanca_409(db, admin_pessoa):
    _, usuario = admin_pessoa
    with pytest.raises(HTTPException) as exc:
        pessoas_service.delete_usuario(db, usuario)
    assert exc.value.status_code == 409
    assert "única pessoa com acesso de administrador" in exc.value.detail


def test_desativar_admin_permitido_quando_existe_outro_ativo(db, admin_pessoa, papeis):
    # Cria um segundo admin
    role = papeis["Administrador"]
    p2 = Pessoa(nome="Segundo Admin", is_funcionario=True, role_id=role.id, ativo=True)
    db.add(p2)
    db.flush()
    db.add(Usuario(pessoa_id=p2.id, email="admin2@empresa.com", senha_hash="hash2", ativo=True))
    db.commit()

    # Agora o primeiro admin pode ser desativado normalmente
    pessoa1, _ = admin_pessoa
    pessoas_service.update_pessoa(db, pessoa1, PessoaUpdate(ativo=False))
    assert pessoa1.ativo is False


# ── Regras de Negócio: Criação e Gestão de Usuários / Logins ─────────────────

def test_criar_usuario_para_pessoa_inexistente_lanca_404(db):
    dados = UsuarioCreate(pessoa_id=99999, email="novo@teste.com", senha="12345678Strong")
    with pytest.raises(HTTPException) as exc:
        pessoas_service.create_usuario(db, dados)
    assert exc.value.status_code == 404


def test_criar_usuario_para_pessoa_que_nao_e_funcionario_lanca_400(db):
    cliente = pessoas_service.create_pessoa(db, PessoaCreate(nome="Cliente Comum", is_cliente=True, is_funcionario=False))
    dados = UsuarioCreate(pessoa_id=cliente.id, email="cliente@teste.com", senha="12345678Strong")
    with pytest.raises(HTTPException) as exc:
        pessoas_service.create_usuario(db, dados)
    assert exc.value.status_code == 400
    assert "não está marcado como funcionário" in exc.value.detail


def test_criar_usuario_para_funcionario_inativo_lanca_400(db, papeis):
    func_inativo = pessoas_service.create_pessoa(
        db, PessoaCreate(nome="Inativo", is_funcionario=True, role_id=papeis["Vendedor"].id)
    )
    func_inativo.ativo = False
    db.commit()

    dados = UsuarioCreate(pessoa_id=func_inativo.id, email="inativo@teste.com", senha="12345678Strong")
    with pytest.raises(HTTPException) as exc:
        pessoas_service.create_usuario(db, dados)
    assert exc.value.status_code == 400
    assert "está inativo" in exc.value.detail


def test_criar_usuario_para_funcionario_sem_papel_lanca_400(db):
    func_sem_papel = pessoas_service.create_pessoa(
        db, PessoaCreate(nome="Sem Papel", is_funcionario=True, role_id=None)
    )
    dados = UsuarioCreate(pessoa_id=func_sem_papel.id, email="sempapel@teste.com", senha="12345678Strong")
    with pytest.raises(HTTPException) as exc:
        pessoas_service.create_usuario(db, dados)
    assert exc.value.status_code == 400
    assert "Defina um papel de acesso" in exc.value.detail


def test_criar_usuario_para_pessoa_que_ja_tem_login_lanca_409(db, admin_pessoa):
    pessoa, _ = admin_pessoa
    dados = UsuarioCreate(pessoa_id=pessoa.id, email="outro@empresa.com", senha="12345678Strong")
    with pytest.raises(HTTPException) as exc:
        pessoas_service.create_usuario(db, dados)
    assert exc.value.status_code == 409
    assert "já possui um acesso" in exc.value.detail


def test_criar_usuario_com_email_duplicado_lanca_409(db, admin_pessoa, papeis):
    p = pessoas_service.create_pessoa(
        db, PessoaCreate(nome="Novo Func", is_funcionario=True, role_id=papeis["Vendedor"].id)
    )
    dados = UsuarioCreate(pessoa_id=p.id, email="admin@empresa.com", senha="12345678Strong")
    with pytest.raises(HTTPException) as exc:
        pessoas_service.create_usuario(db, dados)
    assert exc.value.status_code == 409
    assert "já está em uso" in exc.value.detail


def test_atualizar_usuario_email_duplicado_lanca_409(db, admin_pessoa, papeis):
    p = pessoas_service.create_pessoa(
        db, PessoaCreate(nome="Vendedor 1", is_funcionario=True, role_id=papeis["Vendedor"].id)
    )
    u2 = pessoas_service.create_usuario(
        db, UsuarioCreate(pessoa_id=p.id, email="vendedor@empresa.com", senha="12345678Strong")
    )
    with pytest.raises(HTTPException) as exc:
        pessoas_service.update_usuario(db, u2, UsuarioUpdate(email="admin@empresa.com"))
    assert exc.value.status_code == 409


def test_resetar_senha_e_exclusao_de_usuario(db, papeis):
    p = pessoas_service.create_pessoa(
        db, PessoaCreate(nome="Caixa 1", is_funcionario=True, role_id=papeis["Caixa"].id)
    )
    u = pessoas_service.create_usuario(
        db, UsuarioCreate(pessoa_id=p.id, email="caixa@empresa.com", senha="12345678Strong")
    )
    # Resetar senha
    pessoas_service.resetar_senha(db, u, "novaSenhaSuperForte1")
    assert u.deve_trocar_senha is True

    # Exclusão do usuário
    u_id = u.id
    pessoas_service.delete_usuario(db, u)
    assert pessoas_service.get_usuario(db, u_id) is None


def test_excluir_pessoa_com_usuario_vinculado_faz_cascade(db, papeis):
    p = pessoas_service.create_pessoa(
        db, PessoaCreate(nome="Atendente", is_funcionario=True, role_id=papeis["Vendedor"].id)
    )
    u = pessoas_service.create_usuario(
        db, UsuarioCreate(pessoa_id=p.id, email="atendente@empresa.com", senha="12345678Strong")
    )
    p_id = p.id
    u_id = u.id

    pessoas_service.delete_pessoa(db, p)
    assert pessoas_service.get_pessoa(db, p_id) is None
    assert pessoas_service.get_usuario(db, u_id) is None
