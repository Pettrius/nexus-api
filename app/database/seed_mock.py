"""
Seed com grande volume de dados mockados para o ambiente de desenvolvimento.

Uso:
    python -m app.database.seed_mock
"""

import random
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import create_engine, text

from app.config import settings
from app.core.security import hash_password
from app.database.provisioning import create_catalog_tables, create_tenant_tables
from app.catalog.models import Tenant
from app.modules.empresa.models import Empresa
from app.modules.pessoas.models import Pessoa, Role, Usuario
from app.modules.produtos.models import MovimentacaoEstoque, Produto, ProdutoFornecedor
from app.modules.vendas.models import ItemVenda, Venda, VendaPagamento
from app.modules.financeiros.models import CategoriaFinanceira, FinanceiroTitulo, FormaPagamento


# ── Helpers ──────────────────────────────────────────────────────────────────

def _root_engine():
    return create_engine(
        f"mysql+pymysql://{settings.TENANT_DB_USER}:{settings.TENANT_DB_PASSWORD}@localhost:3306/",
        isolation_level="AUTOCOMMIT",
    )


def _recreate_database(db_name: str) -> None:
    engine = _root_engine()
    with engine.connect() as conn:
        conn.execute(text(f"DROP DATABASE IF EXISTS `{db_name}`"))
        conn.execute(text(f"CREATE DATABASE `{db_name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"))
    engine.dispose()
    print(f"  [OK] Banco '{db_name}' recriado do zero.")


def random_date(start: datetime, end: datetime) -> datetime:
    delta = end - start
    int_delta = (delta.days * 24 * 60 * 60) + delta.seconds
    random_second = random.randrange(int_delta)
    return start + timedelta(seconds=random_second)


def generate_cpf_cnpj():
    return "".join([str(random.randint(0, 9)) for _ in range(11)])


# ── Dados Mockados Base ──────────────────────────────────────────────────────

NOMES_CLIENTES = [
    "Ana Silva", "Carlos Souza", "Beatriz Lima", "Daniel Alves", "Eduardo Costa",
    "Fernanda Gomes", "Gabriel Santos", "Helena Oliveira", "Igor Pereira", "Julia Rodrigues",
    "Kleber Carvalho", "Larissa Martins", "Marcos Rocha", "Natalia Ribeiro", "Otavio Cardoso",
    "Patricia Mendes", "Quintino Barros", "Renata Moraes", "Sergio Dias", "Tatiana Nunes"
]

NOMES_FORNECEDORES = [
    "Tech Distribuidora", "Atacadao dos Fios", "Importadora Global", "Embalagens Brasil",
    "Logistica Expresso", "Informatica Pro", "Mega Suprimentos", "Casa do Logista"
]

PRODUTOS_MOCK = [
    ("Notebook Dell Inspiron", "Eletronicos", 3000, 4500),
    ("Mouse Sem Fio Logitech", "Perifericos", 50, 120),
    ("Teclado Mecanico Redragon", "Perifericos", 150, 300),
    ("Monitor LG 29 Ultrawide", "Monitores", 800, 1300),
    ("Cadeira Office Ergo", "Moveis", 400, 850),
    ("Headset Gamer HyperX", "Audio", 200, 450),
    ("SSD Kingston 1TB", "Armazenamento", 250, 500),
    ("Memoria RAM 16GB Corsair", "Componentes", 180, 350),
    ("Placa de Video RTX 3060", "Componentes", 1500, 2200),
    ("Processador AMD Ryzen 5", "Componentes", 600, 1000),
    ("Placa Mae Asus TUF", "Componentes", 550, 900),
    ("Fonte Corsair 650W", "Componentes", 300, 550),
    ("Gabinete NZXT H510", "Gabinete", 350, 600),
    ("Cooler Master Hyper 212", "Refrigeracao", 120, 250),
    ("Webcam Logitech C920", "Perifericos", 200, 400),
    ("Microfone Fifine", "Audio", 150, 350),
    ("Impressora Epson EcoTank", "Impressoras", 700, 1100),
    ("Roteador TP-Link Archer", "Redes", 150, 300),
    ("Cabo HDMI 2 Metros", "Cabos", 15, 40),
    ("Filtro de Linha Intelbras", "Energia", 30, 70),
]


# ── Seed Principal ───────────────────────────────────────────────────────────

def run_seed() -> None:
    print("\n=== Gerando Seed Mockado ===\n")

    print("[1/9] Recriando bancos de dados...")
    _recreate_database("gestao_comercial_catalogo")
    _recreate_database("gestao_comercial_tenant_demo")

    print("[2/9] Criando tabelas...")
    create_catalog_tables()
    
    from app.database.catalog import SessionLocal
    catalog_db = SessionLocal()
    tenant = Tenant(
        identificador="demo",
        nome="Empresa Demo (Mock)",
        db_host="localhost",
        db_port=3306,
        db_name="gestao_comercial_tenant_demo",
    )
    catalog_db.add(tenant)
    catalog_db.commit()
    catalog_db.refresh(tenant)
    catalog_db.close()
    
    create_tenant_tables(tenant)
    print("  [OK] Tabelas criadas.")

    from app.database.tenant import get_tenant_sessionmaker
    TenantSession = get_tenant_sessionmaker(tenant)
    db = TenantSession()

    try:
        print("[3/9] Cadastrando Empresa e Formas de Pagamento...")
        empresa = Empresa(
            nome="NEXUS INFORMATICA LTDA",
            telefone="11999999999",
            email="contato@nexusinfo.com",
            cidade="Sao Paulo",
            estado="SP",
        )
        db.add(empresa)

        # Categorias
        cat_receita = CategoriaFinanceira(nome="Vendas de Produtos", tipo="receita")
        cat_despesa_fixa = CategoriaFinanceira(nome="Despesas Fixas", tipo="despesa")
        cat_compras = CategoriaFinanceira(nome="Compras de Mercadorias", tipo="despesa")
        db.add_all([cat_receita, cat_despesa_fixa, cat_compras])

        # Formas de Pagamento
        fp_dinheiro = FormaPagamento(nome="Dinheiro", dias_recebimento=0)
        fp_pix = FormaPagamento(nome="Pix", dias_recebimento=0)
        fp_cartao_cred = FormaPagamento(nome="Cartao de Credito", taxa_percentual=Decimal("2.5"), dias_recebimento=30)
        fp_cartao_deb = FormaPagamento(nome="Cartao de Debito", taxa_percentual=Decimal("1.5"), dias_recebimento=1)
        fp_boleto = FormaPagamento(nome="Boleto", taxa_fixa=Decimal("2.50"), dias_recebimento=2)
        db.add_all([fp_dinheiro, fp_pix, fp_cartao_cred, fp_cartao_deb, fp_boleto])
        db.flush()

        print("[4/9] Criando Roles, Usuarios e Pessoas...")
        # Roles
        role_admin = Role(nome="Administrador", descricao="Acesso total")
        role_vendedor = Role(nome="Vendedor", descricao="Acesso a vendas e clientes")
        db.add_all([role_admin, role_vendedor])
        db.flush()

        # Funcionario Admin
        p_admin = Pessoa(nome="Administrador do Sistema", cpf_cnpj=generate_cpf_cnpj(), email="admin@demo.com", is_funcionario=True, role_id=role_admin.id)
        db.add(p_admin)
        db.flush()
        db.add(Usuario(pessoa_id=p_admin.id, email="admin@demo.com", senha_hash=hash_password("admin123")))

        # Funcionarios Vendedores
        vendedores = []
        for i in range(1, 4):
            p_vend = Pessoa(nome=f"Vendedor {i}", cpf_cnpj=generate_cpf_cnpj(), email=f"vendedor{i}@demo.com", is_funcionario=True, role_id=role_vendedor.id)
            db.add(p_vend)
            db.flush()
            db.add(Usuario(pessoa_id=p_vend.id, email=f"vendedor{i}@demo.com", senha_hash=hash_password("vend123")))
            vendedores.append(p_vend)

        # Clientes
        clientes = []
        for nome in NOMES_CLIENTES:
            cliente = Pessoa(nome=nome, cpf_cnpj=generate_cpf_cnpj(), is_cliente=True)
            db.add(cliente)
            clientes.append(cliente)

        # Fornecedores
        fornecedores = []
        for nome in NOMES_FORNECEDORES:
            forn = Pessoa(nome=nome, cpf_cnpj=generate_cpf_cnpj(), is_fornecedor=True)
            db.add(forn)
            fornecedores.append(forn)
        
        db.flush()

        print("[5/9] Cadastrando Produtos e Fornecedores...")
        produtos_cadastrados = []
        for p_nome, p_desc, p_custo, p_venda in PRODUTOS_MOCK:
            prod = Produto(
                nome=p_nome,
                descricao=p_desc,
                codigo_barras=str(random.randint(100000000000, 999999999999)),
                sku=f"SKU-{random.randint(1000, 9999)}",
                preco_custo=Decimal(str(p_custo)),
                preco_venda=Decimal(str(p_venda)),
                estoque_minimo=Decimal("5.0"),
                saldo_atual=Decimal("0"),
                fornecedor_id=random.choice(fornecedores).id
            )
            db.add(prod)
            produtos_cadastrados.append(prod)
        db.flush()

        for prod in produtos_cadastrados:
            pf = ProdutoFornecedor(
                produto_id=prod.id,
                fornecedor_id=prod.fornecedor_id,
                preco_custo=prod.preco_custo,
                prazo_entrega=random.randint(2, 15)
            )
            db.add(pf)

        print("[6/9] Gerando Movimentacoes de Entrada (Estoque Inicial)...")
        for prod in produtos_cadastrados:
            qtd = Decimal(str(random.randint(20, 100)))
            mov = MovimentacaoEstoque(
                produto_id=prod.id,
                usuario_id=p_admin.id,
                tipo_movimentacao="entrada",
                quantidade=qtd,
                preco_unitario=prod.preco_custo,
                motivo="Estoque Inicial",
                data_movimentacao=datetime.now() - timedelta(days=60)
            )
            db.add(mov)
            prod.saldo_atual += qtd
        db.flush()

        print("[7/9] Simulando 100 Vendas (Múltiplos itens, pagamentos e estoque)...")
        formas_pagto_list = [fp_dinheiro, fp_pix, fp_cartao_cred, fp_cartao_deb, fp_boleto]
        
        start_date = datetime.now() - timedelta(days=45)
        end_date = datetime.now()
        
        numero_venda = 1

        for _ in range(100):
            cliente = random.choice(clientes)
            vendedor = random.choice(vendedores)
            data_venda = random_date(start_date, end_date)
            status_venda = "concluida" if random.random() > 0.1 else "cancelada"

            qtd_itens = random.randint(1, 5)
            produtos_venda = random.sample(produtos_cadastrados, qtd_itens)
            
            valor_sem_desconto = Decimal("0")
            itens_venda = []
            
            for prod in produtos_venda:
                qtd_comprada = Decimal(str(random.randint(1, 3)))
                preco_unit = prod.preco_venda
                subtotal = qtd_comprada * preco_unit
                valor_sem_desconto += subtotal
                
                itens_venda.append(ItemVenda(
                    produto_id=prod.id,
                    quantidade=qtd_comprada,
                    preco_unitario=preco_unit,
                    subtotal=subtotal
                ))

            # Desconto aleatório até 10%
            percentual_desc = Decimal(str(random.randint(0, 10))) if random.random() > 0.7 else Decimal("0")
            valor_com_desconto = valor_sem_desconto * (1 - percentual_desc / 100)
            
            # Pagamento único (simplificação)
            fp_escolhida = random.choice(formas_pagto_list)
            taxa_pag = (valor_com_desconto * fp_escolhida.taxa_percentual / 100) + fp_escolhida.taxa_fixa
            valor_liquido = valor_com_desconto - taxa_pag
            
            venda = Venda(
                numero_venda=numero_venda,
                cliente_id=cliente.id,
                vendedor_id=vendedor.id,
                valor_sem_desconto=valor_sem_desconto,
                percentual_desconto=percentual_desc,
                valor_com_desconto=valor_com_desconto,
                valor_taxa_pagamento=taxa_pag,
                valor_liquido=valor_liquido,
                status=status_venda,
                data_venda=data_venda
            )
            db.add(venda)
            db.flush()
            
            # Itens
            for iv in itens_venda:
                iv.venda_id = venda.id
                db.add(iv)
                if status_venda == "concluida":
                    prod_ref = db.get(Produto, iv.produto_id)
                    prod_ref.saldo_atual -= iv.quantidade
                    mov = MovimentacaoEstoque(
                        produto_id=iv.produto_id,
                        usuario_id=vendedor.id,
                        tipo_movimentacao="saida",
                        quantidade=iv.quantidade,
                        preco_unitario=iv.preco_unitario,
                        motivo="Venda",
                        referencia_tipo="venda",
                        referencia_id=venda.id,
                        data_movimentacao=data_venda
                    )
                    db.add(mov)

            # Pagamento
            vpag = VendaPagamento(
                venda_id=venda.id,
                forma_pagamento_id=fp_escolhida.id,
                valor=valor_com_desconto,
                valor_taxa=taxa_pag,
                valor_liquido=valor_liquido
            )
            db.add(vpag)
            db.flush()

            # Titulo a receber
            if status_venda == "concluida":
                db.add(FinanceiroTitulo(
                    tipo="receita",
                    descricao=f"Recebimento Venda {numero_venda}",
                    categoria_id=cat_receita.id,
                    valor=valor_liquido,
                    data_vencimento=data_venda.date() + timedelta(days=fp_escolhida.dias_recebimento),
                    data_pagamento=data_venda.date() + timedelta(days=fp_escolhida.dias_recebimento),
                    status="pago",
                    forma_pagamento_id=fp_escolhida.id,
                    pessoa_id=cliente.id,
                    venda_id=venda.id,
                    data_criacao=data_venda
                ))

            numero_venda += 1

        print("[8/9] Gerando Contas a Pagar (Despesas)...")
        for i in range(1, 4):
            data_venc = datetime.now().date() + timedelta(days=(i*15))
            db.add(FinanceiroTitulo(
                tipo="despesa",
                descricao=f"Aluguel Mes {data_venc.month}",
                categoria_id=cat_despesa_fixa.id,
                valor=Decimal("2500.00"),
                data_vencimento=data_venc,
                status="pendente",
                data_criacao=datetime.now()
            ))

        db.commit()
        print("[9/9] Commit finalizado!")

    except Exception as e:
        db.rollback()
        print(f"Erro ao rodar seed: {e}")
    finally:
        db.close()

    print("\n=== Seed Mockado Concluido! ===\n")
    print("Usuarios criados:")
    print("  - Admin: admin@demo.com / admin123")
    print("  - Vendedores: vendedor1@demo.com ... vendedor3@demo.com / vend123\n")


if __name__ == "__main__":
    run_seed()
