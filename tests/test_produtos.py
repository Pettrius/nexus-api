"""Testes unitários para o módulo de produtos (services e regras de negócio).

Cobre CRUD, buscas, vínculos de fornecedores e movimentações de estoque.
"""
from decimal import Decimal

import pytest
from fastapi import HTTPException

from app.modules.pessoas.models import Pessoa
from app.modules.produtos import service as produtos_service
from app.modules.produtos.schemas import (
    MovimentacaoCreate,
    ProdutoCreate,
    ProdutoFornecedorCreate,
    ProdutoUpdate,
)


@pytest.fixture
def fornecedor(db):
    """Cria uma pessoa marcada como fornecedor para os testes."""
    f = Pessoa(nome="Distribuidora Alfa", is_fornecedor=True, ativo=True)
    db.add(f)
    db.commit()
    db.refresh(f)
    return f



# ── Testes de Service: CRUD de Produto ───────────────────────────────────────

def test_criar_e_obter_produto(db):
    data = ProdutoCreate(
        nome="Teclado Mecânico",
        sku="TEC-01",
        codigo_barras="7891234567890",
        preco_custo=Decimal("150.00"),
        preco_venda=Decimal("299.90"),
        estoque_minimo=Decimal("5"),
        unidade_medida="un",
    )
    produto = produtos_service.create_produto(db, data)
    assert produto.id is not None
    assert produto.nome == "Teclado Mecânico"
    assert produto.saldo_atual == Decimal("0")
    assert produto.ativo is True

    buscado = produtos_service.get_produto(db, produto.id)
    assert buscado is not None
    assert buscado.sku == "TEC-01"


def test_obter_produto_inexistente(db):
    assert produtos_service.get_produto(db, 99999) is None


def test_atualizar_produto(db):
    p = produtos_service.create_produto(
        db, ProdutoCreate(nome="Mouse Óptico", preco_custo=Decimal("20"), preco_venda=Decimal("40"))
    )
    atualizado = produtos_service.update_produto(
        db, p, ProdutoUpdate(nome="Mouse Gamer RGB", preco_venda=Decimal("65.00"))
    )
    assert atualizado.nome == "Mouse Gamer RGB"
    assert atualizado.preco_venda == Decimal("65.00")
    assert atualizado.preco_custo == Decimal("20")  # Não modificado


def test_excluir_produto(db):
    p = produtos_service.create_produto(db, ProdutoCreate(nome="Item Descartável"))
    p_id = p.id
    produtos_service.delete_produto(db, p)
    assert produtos_service.get_produto(db, p_id) is None


# ── Testes de Busca e Filtros ────────────────────────────────────────────────

def test_busca_produtos_por_termo_e_fornecedor(db, fornecedor):
    p1 = produtos_service.create_produto(
        db, ProdutoCreate(nome="Cabo HDMI 2.0", sku="CAB-HDMI", codigo_barras="111222333", fornecedor_id=fornecedor.id)
    )
    p2 = produtos_service.create_produto(
        db, ProdutoCreate(nome="Cabo DisplayPort", sku="CAB-DP", codigo_barras="444555666")
    )
    p3 = produtos_service.create_produto(
        db, ProdutoCreate(nome="Adaptador USB-C", sku="ADP-01", codigo_barras="777888999")
    )

    # Busca por nome
    res_nome = produtos_service.list_produtos(db, busca="DisplayPort")
    assert len(res_nome) == 1
    assert res_nome[0].id == p2.id

    # Busca por SKU
    res_sku = produtos_service.list_produtos(db, busca="ADP-01")
    assert len(res_sku) == 1
    assert res_sku[0].id == p3.id

    # Busca por Código de Barras
    res_barras = produtos_service.list_produtos(db, busca="111222333")
    assert len(res_barras) == 1
    assert res_barras[0].id == p1.id

    # Filtro direto por fornecedor
    res_forn = produtos_service.list_produtos(db, fornecedor_id=fornecedor.id)
    assert len(res_forn) == 1
    assert res_forn[0].id == p1.id

    # Busca com espaço em branco tratado
    res_espacos = produtos_service.list_produtos(db, busca="   HDMI   ")
    assert len(res_espacos) == 1


# ── Testes de Fornecedores do Produto (N:N) ──────────────────────────────────

def test_gerenciamento_fornecedores_do_produto(db, fornecedor):
    p = produtos_service.create_produto(db, ProdutoCreate(nome="Monitor 27 Pol"))

    # Criar vínculo
    pf_data = ProdutoFornecedorCreate(
        produto_id=p.id,
        fornecedor_id=fornecedor.id,
        preco_custo=Decimal("800.00"),
        prazo_entrega=5,
        observacoes="Fornecedor oficial",
    )
    vinculo = produtos_service.create_produto_fornecedor(db, pf_data)
    assert vinculo.id is not None

    # Listar fornecedores
    fornecedores = produtos_service.list_fornecedores_produto(db, p.id)
    assert len(fornecedores) == 1
    assert fornecedores[0].preco_custo == Decimal("800.00")

    # Listar produtos por fornecedor (deve achar pelo vinculo N:N)
    prods_do_fornecedor = produtos_service.list_produtos_por_fornecedor(db, fornecedor.id)
    assert any(prod.id == p.id for prod in prods_do_fornecedor)

    # Deletar vínculo existente e inexistente
    assert produtos_service.delete_produto_fornecedor(db, vinculo.id) is True
    assert produtos_service.delete_produto_fornecedor(db, 99999) is False
    assert len(produtos_service.list_fornecedores_produto(db, p.id)) == 0


# ── Testes de Movimentações de Estoque ────────────────────────────────────────

def test_movimentacao_produto_inexistente_lanca_404(db):
    mov = MovimentacaoCreate(
        produto_id=99999, tipo_movimentacao="entrada", quantidade=Decimal("10"), motivo="Inventário inicial"
    )
    with pytest.raises(HTTPException) as exc:
        produtos_service.create_movimentacao(db, mov)
    assert exc.value.status_code == 404


def test_historico_movimentacoes_e_formatacao(db):
    p = produtos_service.create_produto(db, ProdutoCreate(nome="Papel A4"))

    m1 = produtos_service.create_movimentacao(
        db,
        MovimentacaoCreate(
            produto_id=p.id, tipo_movimentacao="entrada", quantidade=Decimal("50.000"), motivo="Compra de suprimentos"
        ),
        usuario_id=1,
    )
    assert m1.id is not None
    assert m1.quantidade == Decimal("50.000")
    assert produtos_service.get_produto(db, p.id).saldo_atual == Decimal("50.000")

    historico = produtos_service.list_movimentacoes(db, p.id)
    assert len(historico) == 1
    assert historico[0].id == m1.id


def test_movimentacao_saida_estoque_insuficiente_lanca_400(db):
    p = produtos_service.create_produto(db, ProdutoCreate(nome="Mousepad"))
    produtos_service.create_movimentacao(
        db,
        MovimentacaoCreate(
            produto_id=p.id, tipo_movimentacao="entrada", quantidade=Decimal("5"), motivo="Entrada inicial"
        ),
    )
    with pytest.raises(HTTPException) as exc:
        produtos_service.create_movimentacao(
            db,
            MovimentacaoCreate(
                produto_id=p.id, tipo_movimentacao="saida", quantidade=Decimal("10"), motivo="Tentativa excedente"
            ),
        )
    assert exc.value.status_code == 400
    assert "Saída maior que o saldo" in exc.value.detail


def test_movimentacao_saida_com_sucesso_diminui_saldo(db):
    p = produtos_service.create_produto(db, ProdutoCreate(nome="Webcam"))
    produtos_service.create_movimentacao(
        db,
        MovimentacaoCreate(
            produto_id=p.id, tipo_movimentacao="entrada", quantidade=Decimal("20"), motivo="Entrada inicial"
        ),
    )
    produtos_service.create_movimentacao(
        db,
        MovimentacaoCreate(
            produto_id=p.id, tipo_movimentacao="saida", quantidade=Decimal("8"), motivo="Baixa por venda"
        ),
    )
    assert produtos_service.get_produto(db, p.id).saldo_atual == Decimal("12")


def test_formatar_quantidade_utilitario():
    assert produtos_service._quantidade(Decimal("5.000")) == "5"
    assert produtos_service._quantidade(Decimal("2.500")) == "2.5"
    assert produtos_service._quantidade(Decimal("0.000")) == "0"




