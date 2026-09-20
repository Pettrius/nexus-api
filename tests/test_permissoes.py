"""Testes da autorização por papel.

Cobrem o que o modelo promete: o administrador passa em tudo, papel sem a
permissão é barrado, usuário sem papel não faz nada, e a empresa nunca fica
sem administrador.
"""
import pytest
from fastapi import HTTPException

from app.core import authz
from app.core.permissions import Permissao
from app.modules.pessoas import service
from app.modules.pessoas.schemas import (
    PessoaUpdate,
    RoleCreate,
    RoleUpdate,
    UsuarioCreate,
    UsuarioUpdate,
)
from tests.conftest import TENANT_ID_TESTE, criar_funcionario


def resolver(db, usuario):
    return authz.resolver_acesso(db, TENANT_ID_TESTE, usuario.id)


# ── Resolução de permissões ──────────────────────────────────────────────────

def test_administrador_passa_em_qualquer_permissao(db, papeis):
    usuario = criar_funcionario(db, "Ana Admin", papeis["Administrador"])
    acesso = resolver(db, usuario)

    assert acesso.is_admin
    assert all(acesso.pode(p) for p in Permissao)


def test_vendedor_so_tem_as_permissoes_do_papel(db, papeis):
    usuario = criar_funcionario(db, "Bia Vendedora", papeis["Vendedor"])
    acesso = resolver(db, usuario)

    assert acesso.pode(Permissao.VENDAS_CRIAR)
    assert acesso.pode(Permissao.PRODUTOS_LER)
    # Vendedor não mexe no financeiro nem em produtos
    assert not acesso.pode(Permissao.FINANCEIRO_LER)
    assert not acesso.pode(Permissao.PRODUTOS_EDITAR)
    assert not acesso.pode(Permissao.PAPEIS_GERENCIAR)


def test_caixa_nao_cancela_venda(db, papeis):
    usuario = criar_funcionario(db, "Caio Caixa", papeis["Caixa"])
    acesso = resolver(db, usuario)

    assert acesso.pode(Permissao.VENDAS_CRIAR)
    assert not acesso.pode(Permissao.VENDAS_CANCELAR)
    assert not acesso.pode(Permissao.VENDAS_EXCLUIR)


def test_usuario_sem_papel_nao_tem_nenhuma_permissao(db, papeis):
    usuario = criar_funcionario(db, "Sem Papel", None)
    acesso = resolver(db, usuario)

    assert acesso.usuario_ativo
    assert acesso.permissoes_efetivas() == []
    assert not any(acesso.pode(p) for p in Permissao)


def test_usuario_bloqueado_perde_acesso(db, papeis):
    usuario = criar_funcionario(db, "Dado Bloqueado", papeis["Administrador"], usuario_ativo=False)
    assert not resolver(db, usuario).usuario_ativo


def test_funcionario_desativado_perde_acesso(db, papeis):
    usuario = criar_funcionario(db, "Eva Desligada", papeis["Administrador"], ativo=False)
    assert not resolver(db, usuario).usuario_ativo


def test_troca_de_papel_vale_na_proxima_requisicao(db, papeis):
    """O cache é curto, mas a invalidação torna a mudança imediata."""
    usuario = criar_funcionario(db, "Rita Promovida", papeis["Caixa"])
    assert not resolver(db, usuario).pode(Permissao.FINANCEIRO_LER)

    pessoa = service.get_pessoa(db, usuario.pessoa_id)
    service.update_pessoa(db, pessoa, PessoaUpdate(role_id=papeis["Administrador"].id))

    assert resolver(db, usuario).pode(Permissao.FINANCEIRO_LER)


# ── Gestão de papéis ─────────────────────────────────────────────────────────

def test_papel_novo_recebe_apenas_as_permissoes_marcadas(db, papeis):
    role = service.create_role(db, RoleCreate(
        nome="Estoquista",
        descricao="Cuida do estoque",
        permissoes=[Permissao.PRODUTOS_LER.value, Permissao.ESTOQUE_MOVIMENTAR.value],
    ))
    assert role.permissoes == sorted([Permissao.PRODUTOS_LER.value, Permissao.ESTOQUE_MOVIMENTAR.value])
    assert role.is_admin is False

    usuario = criar_funcionario(db, "Théo Estoque", service.get_role(db, role.id))
    acesso = resolver(db, usuario)
    assert acesso.pode(Permissao.ESTOQUE_MOVIMENTAR)
    assert not acesso.pode(Permissao.VENDAS_CRIAR)


def test_permissao_inexistente_e_rejeitada(db, papeis):
    with pytest.raises(HTTPException) as exc:
        service.create_role(db, RoleCreate(nome="Errado", permissoes=["vendas:cancelarr"]))
    assert exc.value.status_code == 400
    assert "desconhecidas" in exc.value.detail


def test_papel_administrador_nao_pode_ser_alterado_nem_excluido(db, papeis):
    admin = papeis["Administrador"]

    with pytest.raises(HTTPException) as exc:
        service.update_role(db, admin, RoleUpdate(nome="Outro nome"))
    assert exc.value.status_code == 400

    with pytest.raises(HTTPException):
        service.set_role_permissoes(db, admin, [Permissao.VENDAS_LER.value])

    with pytest.raises(HTTPException):
        service.delete_role(db, admin)


def test_papel_em_uso_nao_pode_ser_excluido(db, papeis):
    criar_funcionario(db, "Iris Vendedora", papeis["Vendedor"])

    with pytest.raises(HTTPException) as exc:
        service.delete_role(db, papeis["Vendedor"])
    assert exc.value.status_code == 409


def test_editar_permissoes_substitui_o_conjunto(db, papeis):
    atualizado = service.set_role_permissoes(
        db, papeis["Caixa"], [Permissao.VENDAS_LER.value, Permissao.FINANCEIRO_LER.value]
    )
    assert atualizado.permissoes == sorted(
        [Permissao.VENDAS_LER.value, Permissao.FINANCEIRO_LER.value]
    )


# ── Trava do último administrador ────────────────────────────────────────────

def test_nao_remove_o_papel_do_unico_administrador(db, papeis):
    usuario = criar_funcionario(db, "Único Admin", papeis["Administrador"])
    pessoa = service.get_pessoa(db, usuario.pessoa_id)

    with pytest.raises(HTTPException) as exc:
        service.update_pessoa(db, pessoa, PessoaUpdate(role_id=papeis["Caixa"].id))
    assert exc.value.status_code == 409


def test_nao_bloqueia_o_acesso_do_unico_administrador(db, papeis):
    usuario = criar_funcionario(db, "Único Admin", papeis["Administrador"])

    with pytest.raises(HTTPException) as exc:
        service.update_usuario(db, usuario, UsuarioUpdate(ativo=False))
    assert exc.value.status_code == 409


def test_com_dois_administradores_a_troca_e_permitida(db, papeis):
    usuario = criar_funcionario(db, "Admin Um", papeis["Administrador"])
    criar_funcionario(db, "Admin Dois", papeis["Administrador"])

    pessoa = service.get_pessoa(db, usuario.pessoa_id)
    atualizada = service.update_pessoa(db, pessoa, PessoaUpdate(role_id=papeis["Caixa"].id))
    assert atualizada.role_id == papeis["Caixa"].id


# ── Criação de login de funcionário ──────────────────────────────────────────

def test_login_criado_por_admin_exige_troca_de_senha(db, papeis):
    funcionario = criar_funcionario(db, "Novo Func", papeis["Vendedor"])
    db.delete(funcionario)  # queremos criar o usuário pelo service
    db.commit()

    usuario = service.create_usuario(db, UsuarioCreate(
        pessoa_id=funcionario.pessoa_id,
        email="novo.func@teste.com",
        senha="senhaSegura1",
    ))
    assert usuario.deve_trocar_senha is True


def test_nao_cria_login_para_pessoa_sem_papel(db, papeis):
    funcionario = criar_funcionario(db, "Sem Papel", None)
    db.delete(funcionario)
    db.commit()

    with pytest.raises(HTTPException) as exc:
        service.create_usuario(db, UsuarioCreate(
            pessoa_id=funcionario.pessoa_id,
            email="sem.papel@teste.com",
            senha="senhaSegura1",
        ))
    assert exc.value.status_code == 400
    assert "papel de acesso" in exc.value.detail


def test_nao_cria_login_duplicado_para_a_mesma_pessoa(db, papeis):
    funcionario = criar_funcionario(db, "Ja Tem", papeis["Vendedor"])

    with pytest.raises(HTTPException) as exc:
        service.create_usuario(db, UsuarioCreate(
            pessoa_id=funcionario.pessoa_id,
            email="outro.email@teste.com",
            senha="senhaSegura1",
        ))
    assert exc.value.status_code == 409


def test_nao_reutiliza_email_de_login(db, papeis):
    existente = criar_funcionario(db, "Primeiro", papeis["Vendedor"])
    outro = criar_funcionario(db, "Segundo", papeis["Vendedor"])
    db.delete(outro)
    db.commit()

    with pytest.raises(HTTPException) as exc:
        service.create_usuario(db, UsuarioCreate(
            pessoa_id=outro.pessoa_id,
            email=existente.email,
            senha="senhaSegura1",
        ))
    assert exc.value.status_code == 409
