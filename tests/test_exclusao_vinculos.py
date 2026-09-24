"""Excluir cadastro que o histórico ainda usa.

Antes a exclusão ia direto ao banco, que recusava com "violação de
integridade" — mensagem que não diz onde o registro é usado nem o que fazer.
Agora os vínculos são contados antes e o usuário recebe o motivo.
"""
from datetime import date
from decimal import Decimal

import pytest
from fastapi import HTTPException

from app.modules.financeiros.models import FinanceiroTitulo
from app.modules.pessoas import service as pessoas_service
from app.modules.pessoas.models import Pessoa, Usuario
from app.modules.produtos import service as produtos_service
from app.modules.produtos.models import MovimentacaoEstoque, Produto, ProdutoFornecedor
from app.modules.vendas.models import ItemVenda, Venda
from tests.conftest import criar_funcionario


@pytest.fixture
def produto(db):
    p = Produto(nome="Notebook Dell Vostro", sku="NOT-01", preco_custo=Decimal("2800"),
                preco_venda=Decimal("4200"), saldo_atual=Decimal("10"), estoque_minimo=Decimal("2"),
                unidade_medida="un", ativo=True)
    db.add(p)
    db.commit()
    return p


def _vender(db, produto, cliente=None, numero=1):
    venda = Venda(numero_venda=numero, status="concluida", cliente_id=cliente.id if cliente else None,
                  valor_sem_desconto=Decimal("4200"), valor_com_desconto=Decimal("4200"),
                  valor_liquido=Decimal("4200"))
    db.add(venda)
    db.flush()
    db.add(ItemVenda(venda_id=venda.id, produto_id=produto.id, quantidade=Decimal("1"),
                     preco_unitario=Decimal("4200"), subtotal=Decimal("4200")))
    db.commit()
    return venda


# ── Produto ──────────────────────────────────────────────────────────────────

def test_produto_vendido_nao_sai_e_a_mensagem_diz_por_que(db, produto):
    for numero in (1, 2, 3):
        _vender(db, produto, numero=numero)

    with pytest.raises(HTTPException) as erro:
        produtos_service.delete_produto(db, produto)

    assert erro.value.status_code == 409
    assert erro.value.detail == (
        'Não é possível excluir "Notebook Dell Vostro": aparece em 3 vendas. '
        "As vendas precisam continuar mostrando o que foi vendido."
    )
    assert db.get(Produto, produto.id) is not None


def test_uma_venda_no_singular(db, produto):
    _vender(db, produto)

    with pytest.raises(HTTPException) as erro:
        produtos_service.delete_produto(db, produto)

    assert "aparece em 1 venda." in erro.value.detail


def test_produto_sem_vendas_sai_com_o_historico_de_estoque_e_as_cotacoes(db, produto):
    """Era exatamente o caso que o banco recusava: o estoque inicial já bloqueava."""
    fornecedor = Pessoa(nome="Distribuidora", is_fornecedor=True, ativo=True)
    db.add(fornecedor)
    db.flush()
    db.add_all([
        MovimentacaoEstoque(produto_id=produto.id, tipo_movimentacao="entrada", quantidade=Decimal("10"),
                            motivo="Estoque inicial"),
        ProdutoFornecedor(produto_id=produto.id, fornecedor_id=fornecedor.id, preco_custo=Decimal("2700")),
    ])
    db.commit()

    produtos_service.delete_produto(db, produto)

    assert db.query(Produto).count() == 0
    assert db.query(MovimentacaoEstoque).count() == 0
    assert db.query(ProdutoFornecedor).count() == 0


# ── Pessoa ───────────────────────────────────────────────────────────────────

def test_cliente_com_historico_lista_tudo_onde_aparece(db, produto):
    cliente = Pessoa(nome="Maria Cliente", is_cliente=True, ativo=True)
    db.add(cliente)
    db.commit()
    _vender(db, produto, cliente=cliente, numero=1)
    _vender(db, produto, cliente=cliente, numero=2)
    db.add(FinanceiroTitulo(tipo="receita", descricao="Parcela", valor=Decimal("100"),
                            data_vencimento=date.today(), pessoa_id=cliente.id))
    db.commit()

    with pytest.raises(HTTPException) as erro:
        pessoas_service.delete_pessoa(db, cliente)

    assert erro.value.status_code == 409
    assert erro.value.detail == (
        'Não é possível excluir "Maria Cliente": aparece em 2 vendas como cliente '
        "e 1 título financeiro. O histórico precisa continuar apontando para este cadastro."
    )


def test_fornecedor_de_produto_nao_sai(db, produto):
    fornecedor = Pessoa(nome="Distribuidora", is_fornecedor=True, ativo=True)
    db.add(fornecedor)
    db.flush()
    produto.fornecedor_id = fornecedor.id
    db.commit()

    with pytest.raises(HTTPException) as erro:
        pessoas_service.delete_pessoa(db, fornecedor)

    assert "1 produto como fornecedor" in erro.value.detail


def test_pessoa_sem_vinculos_sai_junto_com_o_login(db, papeis):
    usuario = criar_funcionario(db, "Temporário", papeis["Vendedor"])
    pessoa = db.get(Pessoa, usuario.pessoa_id)

    pessoas_service.delete_pessoa(db, pessoa)

    assert db.get(Pessoa, pessoa.id) is None
    assert db.query(Usuario).filter_by(pessoa_id=pessoa.id).count() == 0


# ── Pela API ─────────────────────────────────────────────────────────────────

def test_api_devolve_409_com_a_mensagem_amigavel(cliente_api, db, papeis, produto):
    _vender(db, produto)
    admin = criar_funcionario(db, "Ana", papeis["Administrador"])
    token = cliente_api.post("/auth/login", json={
        "identificador": "demo", "email": admin.email, "senha": "senha-de-teste",
    }).json()["access_token"]

    resposta = cliente_api.delete(f"/produtos/{produto.id}", headers={"Authorization": f"Bearer {token}"})

    assert resposta.status_code == 409
    assert resposta.json()["detail"].startswith('Não é possível excluir "Notebook Dell Vostro"')
