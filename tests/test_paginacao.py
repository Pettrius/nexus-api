"""Paginação e busca no servidor.

As telas carregavam 200 registros e filtravam no navegador: com o cadastro
crescendo, o que passasse de 200 simplesmente não existia para o usuário.
Agora o recorte e o filtro são do banco, e o total vai no X-Total-Count.
"""
from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.core.paginacao import CABECALHO_TOTAL
from app.modules.financeiros.models import CategoriaFinanceira, FinanceiroTitulo
from app.modules.pessoas.models import Pessoa
from app.modules.produtos.models import Produto
from app.modules.vendas.models import ItemVenda, Venda
from tests.conftest import criar_funcionario

SENHA = "senha-de-teste"


@pytest.fixture
def token(cliente_api, db, papeis):
    """Um administrador logado — permissão não é o assunto aqui."""
    usuario = criar_funcionario(db, "Ana Admin", papeis["Administrador"])
    resposta = cliente_api.post("/auth/login", json={
        "identificador": "demo", "email": usuario.email, "senha": SENHA,
    })
    return {"Authorization": f"Bearer {resposta.json()['access_token']}"}


def _total(resposta) -> int:
    return int(resposta.headers[CABECALHO_TOTAL])


# ── Pessoas ──────────────────────────────────────────────────────────────────

@pytest.fixture
def pessoas(db):
    db.add_all([
        Pessoa(nome="Ana Souza", email="ana@loja.com", cidade="Itajubá",
               cpf_cnpj="11144477735", telefone="35999998888", is_cliente=True, ativo=True),
        Pessoa(nome="Bruno Lima", email="bruno@loja.com", cidade="Pouso Alegre",
               is_cliente=True, ativo=True),
        Pessoa(nome="Carla Dias", email="carla@outra.com", cidade="Itajubá",
               is_fornecedor=True, ativo=True),
    ])
    db.commit()


def test_pagina_devolve_o_recorte_e_o_total(cliente_api, token, pessoas):
    resposta = cliente_api.get("/pessoas?skip=0&limit=2", headers=token)

    assert len(resposta.json()) == 2
    assert _total(resposta) == 4  # as três do fixture + a funcionária do login


def test_segunda_pagina_continua_de_onde_a_primeira_parou(cliente_api, token, pessoas):
    primeira = cliente_api.get("/pessoas?skip=0&limit=2", headers=token).json()
    segunda = cliente_api.get("/pessoas?skip=2&limit=2", headers=token).json()

    nomes = [p["nome"] for p in primeira + segunda]
    assert len(set(nomes)) == 4  # ninguém repetido, ninguém pulado


def test_busca_por_nome_filtra_no_banco(cliente_api, token, pessoas):
    resposta = cliente_api.get("/pessoas?busca=bruno", headers=token)

    assert [p["nome"] for p in resposta.json()] == ["Bruno Lima"]
    assert _total(resposta) == 1  # o total acompanha o filtro


def test_busca_encontra_por_cidade_e_email(cliente_api, token, pessoas):
    assert _total(cliente_api.get("/pessoas?busca=itajubá", headers=token)) == 2
    assert _total(cliente_api.get("/pessoas?busca=@outra.com", headers=token)) == 1


def test_busca_por_cpf_com_mascara_encontra_o_cadastro(cliente_api, token, pessoas):
    """O banco guarda só dígitos; o usuário digita com pontuação."""
    resposta = cliente_api.get("/pessoas?busca=111.444.777-35", headers=token)

    assert [p["nome"] for p in resposta.json()] == ["Ana Souza"]


def test_busca_por_telefone_com_mascara(cliente_api, token, pessoas):
    resposta = cliente_api.get("/pessoas?busca=(35) 99999-8888", headers=token)

    assert [p["nome"] for p in resposta.json()] == ["Ana Souza"]


def test_busca_sem_resultado_devolve_lista_vazia_e_total_zero(cliente_api, token, pessoas):
    resposta = cliente_api.get("/pessoas?busca=inexistente", headers=token)

    assert resposta.json() == []
    assert _total(resposta) == 0


# ── Produtos ─────────────────────────────────────────────────────────────────

@pytest.fixture
def produtos(db):
    db.add_all([
        Produto(nome="Caneta Azul", sku="CAN-01", codigo_barras="7891234567890",
                preco_custo=1, preco_venda=2, saldo_atual=10, estoque_minimo=1,
                unidade_medida="un", ativo=True),
        Produto(nome="Caderno 96 folhas", sku="CAD-96", preco_custo=5, preco_venda=12,
                saldo_atual=4, estoque_minimo=2, unidade_medida="un", ativo=True),
    ])
    db.commit()


def test_produtos_buscam_por_nome_sku_e_codigo_de_barras(cliente_api, token, produtos):
    assert _total(cliente_api.get("/produtos?busca=caneta", headers=token)) == 1
    assert _total(cliente_api.get("/produtos?busca=CAD-96", headers=token)) == 1
    assert _total(cliente_api.get("/produtos?busca=7891234567890", headers=token)) == 1
    assert _total(cliente_api.get("/produtos?busca=cad", headers=token)) == 1


# ── Vendas ───────────────────────────────────────────────────────────────────

@pytest.fixture
def vendas(db):
    cliente = Pessoa(nome="Cliente Fiel", is_cliente=True, ativo=True)
    outro = Pessoa(nome="Comprador Avulso", is_cliente=True, ativo=True)
    db.add_all([cliente, outro])
    db.flush()
    db.add_all([
        Venda(numero_venda=1, cliente_id=cliente.id, valor_sem_desconto=Decimal("100"),
              valor_com_desconto=Decimal("100"), valor_liquido=Decimal("100"),
              status="concluida", observacoes="entrega em casa"),
        Venda(numero_venda=2, cliente_id=outro.id, valor_sem_desconto=Decimal("50"),
              valor_com_desconto=Decimal("50"), valor_liquido=Decimal("50"),
              status="cancelada"),
    ])
    db.commit()
    return cliente


def test_venda_encontrada_pelo_nome_do_cliente(cliente_api, token, vendas):
    resposta = cliente_api.get("/vendas/?busca=fiel", headers=token)

    assert [v["numero_venda"] for v in resposta.json()] == [1]


def test_venda_encontrada_pelo_numero(cliente_api, token, vendas):
    resposta = cliente_api.get("/vendas/?busca=%232", headers=token)

    assert [v["numero_venda"] for v in resposta.json()] == [2]


def test_venda_encontrada_pelas_observacoes(cliente_api, token, vendas):
    assert _total(cliente_api.get("/vendas/?busca=entrega", headers=token)) == 1


def test_filtro_de_status_continua_valendo_com_o_total(cliente_api, token, vendas):
    resposta = cliente_api.get("/vendas/?status=concluida", headers=token)

    assert _total(resposta) == 1


def test_periodo_sem_vendas_devolve_vazio(cliente_api, token, vendas):
    ontem = date.today() - timedelta(days=1)
    resposta = cliente_api.get(f"/vendas/?data_fim={ontem.isoformat()}", headers=token)

    assert resposta.json() == []


# ── Títulos financeiros ──────────────────────────────────────────────────────

@pytest.fixture
def titulos(db):
    categoria = CategoriaFinanceira(nome="Aluguel", tipo="despesa")
    pessoa = Pessoa(nome="Imobiliária Central", is_fornecedor=True, ativo=True)
    db.add_all([categoria, pessoa])
    db.flush()
    hoje = date.today()
    db.add_all([
        FinanceiroTitulo(tipo="despesa", descricao="Aluguel da loja", valor=Decimal("1500"),
                         data_vencimento=hoje - timedelta(days=10), status="pendente",
                         categoria_id=categoria.id, pessoa_id=pessoa.id),
        FinanceiroTitulo(tipo="despesa", descricao="Energia", valor=Decimal("300"),
                         data_vencimento=hoje + timedelta(days=10), status="pendente"),
        FinanceiroTitulo(tipo="receita", descricao="Serviço prestado", valor=Decimal("800"),
                         data_vencimento=hoje - timedelta(days=5), status="pago",
                         data_pagamento=hoje),
    ])
    db.commit()


def test_status_vencido_pega_so_o_pendente_fora_do_prazo(cliente_api, token, titulos):
    """'vencido' não é um status gravado: é pendente que passou da data."""
    resposta = cliente_api.get("/titulos?status=vencido", headers=token)

    assert [t["descricao"] for t in resposta.json()] == ["Aluguel da loja"]
    assert _total(resposta) == 1


def test_busca_encontra_pelo_nome_da_pessoa(cliente_api, token, titulos):
    resposta = cliente_api.get("/titulos?busca=imobiliária", headers=token)

    assert [t["descricao"] for t in resposta.json()] == ["Aluguel da loja"]


def test_busca_encontra_pelo_nome_da_categoria(cliente_api, token, titulos):
    assert _total(cliente_api.get("/titulos?busca=aluguel", headers=token)) == 1


def test_periodo_por_data_de_pagamento(cliente_api, token, titulos):
    hoje = date.today().isoformat()
    resposta = cliente_api.get(
        f"/titulos?data_tipo=pagamento&data_inicio={hoje}&data_fim={hoje}",
        headers=token,
    )

    assert [t["descricao"] for t in resposta.json()] == ["Serviço prestado"]


def test_periodo_por_qualquer_data_soma_os_dois_criterios(cliente_api, token, titulos):
    hoje = date.today()
    resposta = cliente_api.get(
        "/titulos?data_tipo=qualquer"
        f"&data_inicio={(hoje - timedelta(days=6)).isoformat()}&data_fim={hoje.isoformat()}",
        headers=token,
    )

    # O título pago entra pelo vencimento e pelo pagamento — uma vez só.
    assert [t["descricao"] for t in resposta.json()] == ["Serviço prestado"]


def test_total_reflete_o_filtro_e_nao_a_pagina(cliente_api, token, titulos):
    resposta = cliente_api.get("/titulos?tipo=despesa&limit=1", headers=token)

    assert len(resposta.json()) == 1
    assert _total(resposta) == 2


# ── Nomes resolvidos pelo servidor ───────────────────────────────────────────

def test_venda_traz_o_nome_do_cliente(cliente_api, token, vendas):
    """A tela montava o nome a partir de uma lista de pessoas carregada à parte:
    quem não estivesse nela virava 'Consumidor Final'."""
    resposta = cliente_api.get("/vendas/?busca=fiel", headers=token)

    assert resposta.json()[0]["cliente_nome"] == "Cliente Fiel"


def test_titulo_traz_nome_de_pessoa_e_categoria(cliente_api, token, titulos):
    resposta = cliente_api.get("/titulos?busca=aluguel da loja", headers=token)
    titulo = resposta.json()[0]

    assert titulo["pessoa_nome"] == "Imobiliária Central"
    assert titulo["categoria_nome"] == "Aluguel"


def test_titulo_sem_vinculo_nao_inventa_nome(cliente_api, token, titulos):
    resposta = cliente_api.get("/titulos?busca=energia", headers=token)
    titulo = resposta.json()[0]

    assert titulo["pessoa_nome"] is None
    assert titulo["categoria_nome"] is None


# ── Seletores das telas de lançamento ────────────────────────────────────────

def test_filtro_por_tipo_separa_clientes_de_fornecedores(cliente_api, token, pessoas):
    """O seletor de cliente da venda pede só clientes — senão gasta metade das
    vagas da lista com fornecedor e colaborador."""
    resposta = cliente_api.get("/pessoas?tipo=cliente", headers=token)
    nomes = [p["nome"] for p in resposta.json()]

    assert "Ana Souza" in nomes and "Bruno Lima" in nomes
    assert "Carla Dias" not in nomes  # é fornecedora


def test_contato_sem_marcacao_conta_como_cliente(cliente_api, token, db):
    """Cadastro de balcão, sem marcar nada, também compra."""
    db.add(Pessoa(nome="Contato Avulso", ativo=True))
    db.commit()

    nomes = [p["nome"] for p in cliente_api.get("/pessoas?tipo=cliente", headers=token).json()]

    assert "Contato Avulso" in nomes


def test_filtro_por_tipo_colaborador(cliente_api, token, pessoas):
    nomes = [p["nome"] for p in cliente_api.get("/pessoas?tipo=colaborador", headers=token).json()]

    assert nomes == ["Ana Admin"]  # a funcionária criada para o login


def test_item_da_venda_traz_o_nome_do_produto(cliente_api, token, db, produtos):
    """A tela de detalhes lia o nome de uma lista de produtos carregada à parte."""
    venda = Venda(numero_venda=9, valor_sem_desconto=Decimal("2"), valor_com_desconto=Decimal("2"),
                  valor_liquido=Decimal("2"), status="concluida")
    db.add(venda)
    db.flush()
    db.add(ItemVenda(venda_id=venda.id, produto_id=1, quantidade=Decimal("1"),
                     preco_unitario=Decimal("2"), subtotal=Decimal("2")))
    db.commit()

    itens = cliente_api.get(f"/vendas/{venda.id}/itens", headers=token).json()

    assert itens[0]["produto_nome"] == "Caneta Azul"
