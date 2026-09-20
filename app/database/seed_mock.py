"""
Seed de Desenvolvimento Completo e Contemporâneo para o IntelliData ERP.

Gera um ecossistema realista cobrindo:
- Catálogo amplo de produtos com mix saudável, críticos e em ruptura (saldo 0).
- Múltiplos fornecedores por item com diferentes prazos e custos para cotação comparativa.
- 160+ vendas distribuídas temporalmente (concluídas, orçamentos/prospectos e canceladas).
- Títulos financeiros completos (pagos, fluxo futuro a vencer e inadimplência/atrasos).
- Usuários (Admin, Vendedores), Clientes PF/PJ e Configuração da IA.

Uso:
    python -m app.database.seed_mock
"""

import random
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import create_engine, text

from app.catalog.models import Tenant
from app.config import settings
from app.core.permissions import PERMISSOES_VENDEDOR, Permissao
from app.core.security import hash_password
from app.database.provisioning import create_catalog_tables, create_tenant_tables
from app.modules.ai.models import AIConfiguracao
from app.modules.empresa.models import Empresa
from app.modules.financeiros.models import CategoriaFinanceira, FinanceiroTitulo, FormaPagamento
from app.modules.pessoas.models import Pessoa, Role, RolePermissao, Usuario
from app.modules.produtos.models import MovimentacaoEstoque, Produto, ProdutoFornecedor
from app.modules.vendas.models import ItemVenda, Venda, VendaPagamento

# ── Helpers de Conexão e Banco ────────────────────────────────────────────────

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


def _random_date(start: datetime, end: datetime) -> datetime:
    delta = end - start
    int_delta = int((delta.days * 24 * 60 * 60) + delta.seconds)
    if int_delta <= 0:
        return start
    random_second = random.randrange(int_delta)
    return start + timedelta(seconds=random_second)


def _gen_cpf():
    n = [random.randint(0, 9) for _ in range(9)]
    d1 = sum(x * y for x, y in zip(n, range(10, 1, -1), strict=False)) % 11
    d1 = 0 if d1 < 2 else 11 - d1
    n.append(d1)
    d2 = sum(x * y for x, y in zip(n, range(11, 1, -1), strict=False)) % 11
    d2 = 0 if d2 < 2 else 11 - d2
    n.append(d2)
    return "".join(map(str, n))


def _gen_cnpj():
    n = [random.randint(0, 9) for _ in range(8)] + [0, 0, 0, 1]
    v1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    d1 = sum(x * y for x, y in zip(n, v1, strict=False)) % 11
    d1 = 0 if d1 < 2 else 11 - d1
    n.append(d1)
    v2 = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    d2 = sum(x * y for x, y in zip(n, v2, strict=False)) % 11
    d2 = 0 if d2 < 2 else 11 - d2
    n.append(d2)
    return "".join(map(str, n))


# ── Catálogo de Dados Realistas ───────────────────────────────────────────────

CLIENTES_DADOS = [
    ("Tech Solutions Informatica ME", _gen_cnpj(), "contato@techsolutions.com.br", "11987654321", "São Paulo", "SP", False),
    ("Supermercado Central de Alfenas", _gen_cnpj(), "compras@centralalfenas.com.br", "35998123456", "Alfenas", "MG", False),
    ("Clinica Medica Santa Clara", _gen_cnpj(), "adm@santaclarasaude.med.br", "35988223344", "Pouso Alegre", "MG", False),
    ("Auto Pecas & Oficina Mineira", _gen_cnpj(), "financeiro@oficinamineira.com.br", "35991445566", "Santa Rita do Sapucai", "MG", False),
    ("Escritorio Contabil Alfa", _gen_cnpj(), "suporte@alfacontabilidade.cnt.br", "35999001122", "Itajuba", "MG", False),
    ("Colegio Horizonte Saber", _gen_cnpj(), "ti@horizonte.edu.br", "11977334455", "Campinas", "SP", False),
    ("Studio Arquitetura & Design", _gen_cnpj(), "contato@studioarqdesign.com", "11981819292", "Sao Jose dos Campos", "SP", False),
    ("Restaurante e Churrascaria Boiadeiro", _gen_cnpj(), "gerencia@boiadeiro.com.br", "35992223311", "Varginha", "MG", False),
    ("Farmacia Vida & Saude", _gen_cnpj(), "compras@vidasaudefarma.com.br", "35987112233", "Caxambu", "MG", False),
    ("Academia PowerFit Center", _gen_cnpj(), "adm@powerfitcenter.com.br", "11993344556", "Ribeirao Preto", "SP", False),
    ("Ana Beatriz Silveira", _gen_cpf(), "anasilveira@gmail.com", "35991234567", "Santa Rita do Sapucai", "MG", True),
    ("Carlos Eduardo Souza", _gen_cpf(), "carlosedu@yahoo.com.br", "35988776655", "Pouso Alegre", "MG", True),
    ("Mariana Costa Ribeiro", _gen_cpf(), "mari.costa@outlook.com", "35999887766", "Itajuba", "MG", True),
    ("Rodrigo Mendonca Alves", _gen_cpf(), "rodrigo.alves@gmail.com", "11981112233", "Sao Paulo", "SP", True),
    ("Fernanda Lima Carvalho", _gen_cpf(), "fe.lima.carvalho@gmail.com", "35997654321", "Alfenas", "MG", True),
    ("Gabriel Santos Rocha", _gen_cpf(), "gabriel.rocha@tech.com", "35984445566", "Varginha", "MG", True),
    ("Juliana Barbosa Dias", _gen_cpf(), "juliana.dias@hotmail.com", "11972223344", "Campinas", "SP", True),
    ("Marcos Vinicius Pereira", _gen_cpf(), "marcos.pereira88@gmail.com", "35991556677", "Santa Rita do Sapucai", "MG", True),
    ("Patricia Gomes Duarte", _gen_cpf(), "patricia.duarte@adv.br", "35988990011", "Pouso Alegre", "MG", True),
    ("Bruno Henrique Castro", _gen_cpf(), "bruno.castro.ti@gmail.com", "11983334455", "Sao Paulo", "SP", True),
    ("Tatiane Martins Nunes", _gen_cpf(), "tati.nunes@gmail.com", "35998001133", "Itajuba", "MG", True),
    ("Lucas Fernandes Ramos", _gen_cpf(), "lucas.ramos@uol.com.br", "35992334455", "Alfenas", "MG", True),
    ("Helena Faria Nogueira", _gen_cpf(), "helena.nogueira@gmail.com", "35981119988", "Caxambu", "MG", True),
    ("Diego Moreira Borges", _gen_cpf(), "diego.borges@eng.br", "11994445566", "Sao Jose dos Campos", "SP", True),
    ("Camila Toledo Vasconcelos", _gen_cpf(), "camila.toledo@gmail.com", "35999112244", "Santa Rita do Sapucai", "MG", True),
]

FORNECEDORES_DADOS = [
    ("Distribuidora Tech Global Brasil", _gen_cnpj(), "pedidos@techglobalbrasil.com.br", "1133004400", "Hardware e Monitores", 3),
    ("Infortec Cabos & Conectores", _gen_cnpj(), "vendas@inforteccabos.com.br", "1122003300", "Cabos e Redes", 5),
    ("MicroPower Componentes Ltda", _gen_cnpj(), "comercial@micropower.com.br", "1938001100", "Fontes e Placas", 4),
    ("MegaStock Perifericos & Acessorios", _gen_cnpj(), "atendimento@megastock.com.br", "3534710000", "Mouses e Teclados", 2),
    ("Alvorada Redes & Servidores", _gen_cnpj(), "contato@alvoradaredes.com.br", "1140005500", "Roteadores e Switches", 7),
    ("GamerPro Importacoes Oficiais", _gen_cnpj(), "import@gamerpro.com.br", "1131009900", "Placas de Video e Headsets", 6),
    ("Silicon Minas Distribuicao", _gen_cnpj(), "pedidos@siliconminas.com.br", "3536290000", "Memorias e Processadores", 2),
    ("ErgoOffice Moveis Corporativos", _gen_cnpj(), "vendas@ergooffice.com.br", "1135008800", "Cadeiras e Suportes", 8),
]

# (Nome, SKU, Custo, Venda, Minimo, Saldo, Descricao, Categoria_Forn_Idx)
PRODUTOS_CATALOGO = [
    # ── Saudáveis ─────────────────────────────────────────────────────────────
    ("Notebook Dell Vostro 15 i5 16GB SSD 512GB", "NOT-DELL-V15", 2800.0, 4200.0, 3.0, 12.0, "Notebook empresarial com tela 15.6 FHD antirreflexo e Windows 11 Pro", 0),
    ("Mouse Sem Fio Logitech MX Anywhere 3S", "MOU-LOG-MX3S", 180.0, 349.0, 5.0, 24.0, "Mouse compacto de alta precisao com sensor Darkfield 8000 DPI", 3),
    ("Teclado Mecanico Redragon Kumara Switch Blue", "TEC-RED-KUM", 120.0, 239.0, 6.0, 18.0, "Teclado mecanico compacto TKL com iluminacao RGB e keycaps doubleshot", 3),
    ("Monitor Profissional Dell 27 4K UHD IPS", "MON-DEL-27-4K", 1400.0, 2299.0, 2.0, 8.0, "Monitor 27 polegadas 4K HDR com conexao USB-C e ajuste de altura", 0),
    ("Cadeira Ergonomica Office ErgoChair Pro", "CAD-ERG-PRO", 550.0, 1090.0, 3.0, 9.0, "Cadeira com apoio lombar ajustavel, bracos 3D e certificado NR17", 7),
    ("Headset Gamer HyperX Cloud II Wireless", "HDS-HYP-CL2W", 380.0, 699.0, 4.0, 14.0, "Headset sem fio com som surround 7.1 e bateria de 30 horas", 5),
    ("Roteador Mesh Wi-Fi 6 TP-Link Deco X50 (Kit 2)", "ROT-TPL-DECX50", 480.0, 899.0, 2.0, 7.0, "Sistema de Wi-Fi em malha com velocidade de ate 3000 Mbps", 4),
    ("Switch Gigabit 24 Portas TP-Link Rack 19", "SWI-TPL-24P-GB", 320.0, 599.0, 2.0, 6.0, "Switch gerenciável Layer 2 com carcaça de aço montável em rack", 4),
    ("Webcam Full HD Logitech C920s Pro com Tampa", "WEB-LOG-C920S", 220.0, 399.0, 4.0, 16.0, "Webcam 1080p com microfones duplos e foco automatico", 3),
    ("Microfone Condensador USB Fifine AmpliGame A6V", "MIC-FIF-A6V", 140.0, 289.0, 3.0, 11.0, "Microfone com iluminacao RGB, filtro pop e botao de mute por toque", 5),
    ("Impressora Tanque de Tinta Epson EcoTank L3250", "IMP-EPS-L3250", 720.0, 1199.0, 3.0, 10.0, "Multifuncional wireless com baixissimo custo de impressao", 0),
    ("Cabo HDMI 2.1 Ultra High Speed 8K 2 Metros", "CAB-HDMI-8K-2M", 18.0, 49.9, 10.0, 45.0, "Cabo com suporte a 48 Gbps, HDR dinamico e eARC", 1),
    ("Gabinete Gamer NZXT H5 Flow Vidro Temperado", "GAB-NZX-H5F", 340.0, 589.0, 2.0, 8.0, "Gabinete Mid-Tower com fluxo de ar otimizado e painel frontal perfurado", 2),
    ("Water Cooler Cooler Master MasterLiquid 240L", "WCL-CLM-240L", 260.0, 479.0, 3.0, 9.0, "Refrigeracao liquida com radiador de 240mm e fans ARGB silenciosas", 2),
    ("Placa Mae Asus TUF Gaming B550M-Plus Wi-Fi II", "MB-ASU-B550M", 580.0, 949.0, 3.0, 11.0, "Placa-mae AM4 com PCIe 4.0, VRM robusto e Wi-Fi 6 integrado", 2),
    ("Nobreak APC Back-UPS 1200VA Bivolt 6 Tomadas", "NBR-APC-1200VA", 450.0, 799.0, 2.0, 7.0, "Estabilizador e nobreak inteligente com protecao contra surtos", 2),
    ("Adaptador Bluetooth 5.3 USB Ugreen Dongle", "ADP-UGR-BT53", 22.0, 59.9, 8.0, 32.0, "Adaptador de longo alcance para conexao de audio e perifericos", 1),

    # ── Críticos (Saldo <= Mínimo) ────────────────────────────────────────────
    ("SSD Kingston NV2 1TB NVMe M.2 2280 3500MB/s", "SSD-NV2-1TB", 240.0, 449.0, 10.0, 3.0, "SSD PCIe 4.0 de alta velocidade para upgrades de notebooks e desktops", 6),
    ("Fonte Corsair CV650 650W 80 Plus Bronze", "FON-COR-650W", 280.0, 489.0, 8.0, 2.0, "Fonte de alimentacao eficiente com certificacao 80 Plus Bronze e PFC Ativo", 2),
    ("Placa de Video Galax GeForce RTX 4060 8GB GDDR6", "GPU-GAL-RTX4060", 1550.0, 2299.0, 5.0, 1.0, "Placa de video com suporte a DLSS 3 e Ray Tracing de ultima geracao", 5),
    ("Filtro de Linha DPS Clamper iClamper Energia 5", "FLT-CLA-5T", 32.0, 69.9, 15.0, 4.0, "Protetor contra raios e surtos eletricos com varistores de oxido de zinco", 1),
    ("Cabo de Rede Furukawa Gigalan Cat6 U/UTP 305m", "CAB-FUR-CAT6-305M", 520.0, 890.0, 6.0, 2.0, "Caixa de cabo homologado 100% cobre para instalacoes estruturadas", 1),

    # ── Ruptura Total (Saldo = 0) ─────────────────────────────────────────────
    ("Processador AMD Ryzen 7 5700X 8-Core 16-Threads", "CPU-AMD-R7-5700X", 780.0, 1299.0, 5.0, 0.0, "Processador de alto desempenho sem cooler incluso para socket AM4", 6),
    ("Memoria RAM Kingston Fury Beast 16GB DDR4 3200MHz", "RAM-KIN-16GB-3200", 145.0, 269.0, 12.0, 0.0, "Modulo de memoria com dissipador de calor preto e suporte a Intel XMP", 6),
    ("Monitor Gamer LG UltraGear 24 IPS 144Hz 1ms", "MON-LG-24-144", 620.0, 999.0, 6.0, 0.0, "Monitor gamer com FreeSync Premium, HDR10 e conexoes HDMI/DisplayPort", 0),
]


# ── Execução Principal do Seed ────────────────────────────────────────────────

def run_seed() -> None:
    print("")
    print("==================================================================")
    print("   IntelliData ERP - Gerando Base de Dados Contemporânea e Realista     ")
    print("==================================================================")
    print("")

    print("[1/9] Recriando bancos de dados no MySQL...")
    _recreate_database("gestao_comercial_catalogo")
    _recreate_database("gestao_comercial_tenant_demo")

    print("[2/9] Inicializando tabelas do catálogo e tenant demo...")
    create_catalog_tables()

    from app.database.catalog import SessionLocal
    cat_session = SessionLocal()
    tenant = Tenant(
        identificador="demo",
        nome="IntelliData Informática & Automação Comercial",
        db_host="localhost",
        db_port=3306,
        db_name="gestao_comercial_tenant_demo",
        is_platform_admin=True,  # tenant de administração da plataforma
    )
    cat_session.add(tenant)
    cat_session.commit()
    cat_session.refresh(tenant)
    cat_session.close()

    create_tenant_tables(tenant)
    print(f"  [OK] Tenant demo provisionado com sucesso (id={tenant.id}).")

    from app.database.tenant import get_tenant_sessionmaker
    TenantSession = get_tenant_sessionmaker(tenant)
    db = TenantSession()

    try:
        # ── 1. Dados da Empresa e Configuração IA ─────────────────────────────
        print("[3/9] Configurando Empresa, Categorias Financeiras e Formas de Pagamento...")
        empresa = Empresa(
            nome="INTELLIDATA INFORMÁTICA & AUTOMAÇÃO LTDA",
            telefone="3534719000",
            email="contato@intellidata.com.br",
            cidade="Santa Rita do Sapucaí",
            estado="MG",
        )
        db.add(empresa)

        # Configuração da IA
        ai_config = AIConfiguracao(
            provedor_padrao="gemini",
            gemini_modelo="gemini-3.5-flash",
            ollama_modelo="granite3.2",
        )
        db.add(ai_config)

        # Categorias Financeiras
        cat_rec_vendas = CategoriaFinanceira(nome="Vendas de Produtos", tipo="receita", descricao="Faturamento de vendas no balcão e online")
        cat_rec_servicos = CategoriaFinanceira(nome="Serviços Técnicos e Manutenção", tipo="receita", descricao="Mão de obra e suporte técnico")
        cat_desp_compras = CategoriaFinanceira(nome="Compras de Mercadorias / Estoque", tipo="despesa", descricao="Pagamentos a fornecedores de produtos")
        cat_desp_fixas = CategoriaFinanceira(nome="Despesas Operacionais & Fixas", tipo="despesa", descricao="Aluguel, luz, internet e condomínio")
        cat_desp_folha = CategoriaFinanceira(nome="Folha de Pagamento & Pró-labore", tipo="despesa", descricao="Salários e retiradas de sócios")
        cat_desp_impostos = CategoriaFinanceira(nome="Impostos & Taxas Fiscais", tipo="despesa", descricao="Simples Nacional e tributos")

        db.add_all([
            cat_rec_vendas, cat_rec_servicos,
            cat_desp_compras, cat_desp_fixas, cat_desp_folha, cat_desp_impostos
        ])

        # Formas de Pagamento
        fp_dinheiro = FormaPagamento(nome="Dinheiro", taxa_percentual=Decimal("0.0"), taxa_fixa=Decimal("0.0"), dias_recebimento=0)
        fp_pix = FormaPagamento(nome="Pix", taxa_percentual=Decimal("0.0"), taxa_fixa=Decimal("0.0"), dias_recebimento=0)
        fp_debito = FormaPagamento(nome="Cartão de Débito", taxa_percentual=Decimal("1.49"), taxa_fixa=Decimal("0.0"), dias_recebimento=1)
        fp_credito_1x = FormaPagamento(nome="Cartão de Crédito 1x", taxa_percentual=Decimal("2.99"), taxa_fixa=Decimal("0.0"), dias_recebimento=30)
        fp_credito_parc = FormaPagamento(nome="Cartão de Crédito 4x", taxa_percentual=Decimal("4.50"), taxa_fixa=Decimal("0.0"),
                                         dias_recebimento=30, numero_parcelas=4, intervalo_dias=30)
        fp_boleto = FormaPagamento(nome="Boleto Bancário", taxa_percentual=Decimal("0.0"), taxa_fixa=Decimal("2.90"), dias_recebimento=2)

        formas_pagto_list = [fp_dinheiro, fp_pix, fp_debito, fp_credito_1x, fp_credito_parc, fp_boleto]
        db.add_all(formas_pagto_list)
        db.flush()

        # ── 2. Roles, Usuários e Pessoas ──────────────────────────────────────
        print("[4/9] Criando Equipe Comercial, Clientes e Fornecedores...")
        role_admin = Role(
            nome="Administrador",
            descricao="Acesso irrestrito a configurações, financeiro e estoque",
            is_admin=True,  # acesso total, sem lista fixa de permissões
        )
        role_vendedor = Role(nome="Vendedor", descricao="Acesso a vendas, pedidos, clientes e catálogo")
        role_vendedor.permissoes = [RolePermissao(permissao=p.value) for p in PERMISSOES_VENDEDOR]
        role_financeiro = Role(nome="Financeiro", descricao="Acesso ao módulo financeiro e relatórios")
        role_financeiro.permissoes = [
            RolePermissao(permissao=p.value)
            for p in [
                Permissao.FINANCEIRO_LER,
                Permissao.FINANCEIRO_CRIAR,
                Permissao.FINANCEIRO_EDITAR,
                Permissao.FINANCEIRO_EXCLUIR,
                Permissao.FINANCEIRO_CONFIGURAR,
                Permissao.VENDAS_LER,
                Permissao.PESSOAS_LER,
                Permissao.PRODUTOS_LER,
                Permissao.EMPRESA_LER,
                Permissao.IA_USAR,
            ]
        ]
        db.add_all([role_admin, role_vendedor, role_financeiro])
        db.flush()

        # Administrador
        p_admin = Pessoa(
            nome="Administrador do Sistema",
            cpf_cnpj=_gen_cpf(),
            email="admin@demo.com",
            telefone="35999001100",
            is_funcionario=True,
            role_id=role_admin.id,
            ativo=True
        )
        db.add(p_admin)
        db.flush()
        db.add(Usuario(pessoa_id=p_admin.id, email="admin@demo.com", senha_hash=hash_password("admin123"), ativo=True))

        # 3 Vendedores
        vendedores_dados = [
            ("Lucas Sales Oliveira", "vendedor1@demo.com", "35991112233"),
            ("Camila Rocha Mendes", "vendedor2@demo.com", "35988223344"),
            ("Rafael Costa Duarte", "vendedor3@demo.com", "35997334455"),
        ]
        vendedores = []
        for v_nome, v_email, v_tel in vendedores_dados:
            p_vend = Pessoa(
                nome=v_nome,
                cpf_cnpj=_gen_cpf(),
                email=v_email,
                telefone=v_tel,
                is_funcionario=True,
                role_id=role_vendedor.id,
                ativo=True
            )
            db.add(p_vend)
            db.flush()
            db.add(Usuario(pessoa_id=p_vend.id, email=v_email, senha_hash=hash_password("vend123"), ativo=True))
            vendedores.append(p_vend)

        # Fornecedores
        fornecedores = []
        for f_nome, f_cnpj, f_email, f_tel, f_obs, f_prazo in FORNECEDORES_DADOS:
            forn = Pessoa(
                nome=f_nome,
                cpf_cnpj=f_cnpj,
                email=f_email,
                telefone=f_tel,
                is_fornecedor=True,
                ativo=True
            )
            db.add(forn)
            fornecedores.append((forn, f_prazo, f_obs))
        db.flush()

        # Clientes
        clientes = []
        for c_nome, c_doc, c_email, c_tel, _c_cid, _c_uf, _c_is_pf in CLIENTES_DADOS:
            cli = Pessoa(
                nome=c_nome,
                cpf_cnpj=c_doc,
                email=c_email,
                telefone=c_tel,
                is_cliente=True,
                ativo=True
            )
            db.add(cli)
            clientes.append(cli)
        db.flush()

        # ── 3. Catálogo de Produtos e Cotações com Fornecedores ───────────────
        print("[5/9] Cadastrando Catálogo de Produtos, Saldos e Vínculos com Fornecedores...")
        produtos_obj = []
        for p_nome, p_sku, p_custo, p_venda, p_min, p_saldo, p_desc, forn_idx in PRODUTOS_CATALOGO:
            forn_principal, forn_prazo, _ = fornecedores[forn_idx]
            prod = Produto(
                nome=p_nome,
                descricao=p_desc,
                codigo_barras=f"789{random.randint(1000000000, 9999999999)}",
                sku=p_sku,
                unidade_medida="un",
                preco_custo=Decimal(str(p_custo)),
                preco_venda=Decimal(str(p_venda)),
                estoque_minimo=Decimal(str(p_min)),
                saldo_atual=Decimal(str(p_saldo)),
                fornecedor_id=forn_principal.id,
                ativo=True
            )
            db.add(prod)
            produtos_obj.append((prod, forn_idx))
        db.flush()

        # Vincula fornecedores e gera fornecedores alternativos para cotação comparativa
        for prod, forn_idx in produtos_obj:
            forn_principal, prazo_base, _ = fornecedores[forn_idx]
            # Fornecedor Principal
            pf1 = ProdutoFornecedor(
                produto_id=prod.id,
                fornecedor_id=forn_principal.id,
                preco_custo=prod.preco_custo,
                prazo_entrega=prazo_base,
                observacoes="Fornecedor homologado principal"
            )
            db.add(pf1)

            # Para produtos críticos ou de alto valor, adiciona fornecedor alternativo com prazo diferente
            if prod.saldo_atual <= prod.estoque_minimo:
                alt_idx = (forn_idx + 1) % len(fornecedores)
                forn_alt, _, _ = fornecedores[alt_idx]
                custo_alt = prod.preco_custo * Decimal("1.06")  # 6% mais caro porém entrega rápida
                pf2 = ProdutoFornecedor(
                    produto_id=prod.id,
                    fornecedor_id=forn_alt.id,
                    preco_custo=round(custo_alt, 2),
                    prazo_entrega=max(1, prazo_base - 2),
                    observacoes="Fornecedor express para pedidos emergenciais"
                )
                db.add(pf2)

        # ── 4. Histórico de Movimentações de Estoque ───────────────────────────
        print("[6/9] Registrando Entradas de Estoque Inicial e Histórico...")
        data_base_inicial = datetime.now() - timedelta(days=90)
        for prod, _ in produtos_obj:
            qtd_inicial = prod.saldo_atual + Decimal(str(random.randint(15, 35)))
            mov = MovimentacaoEstoque(
                produto_id=prod.id,
                usuario_id=p_admin.id,
                tipo_movimentacao="entrada",
                quantidade=qtd_inicial,
                preco_unitario=prod.preco_custo,
                motivo="Estoque Inicial / Aquisição de Lote",
                data_movimentacao=data_base_inicial
            )
            db.add(mov)
        db.flush()

        # ── 5. Simulação de 160+ Vendas Temporais e Pagamentos ─────────────────
        print("[7/9] Simulando 160 Vendas realistas nos últimos 90 dias até hoje...")
        hoje = datetime.now()
        data_inicio_vendas = hoje - timedelta(days=88)

        total_vendas_gerar = 160
        numero_venda_seq = 1001

        for _ in range(total_vendas_gerar):
            # Distribui vendas com maior concentração nos últimos 30 dias
            if random.random() < 0.65:
                # 65% das vendas nos últimos 30 dias
                v_data = _random_date(hoje - timedelta(days=30), hoje)
            else:
                # 35% das vendas entre 90 e 30 dias atrás
                v_data = _random_date(data_inicio_vendas, hoje - timedelta(days=30))

            vendedor = random.choice(vendedores)
            cliente = random.choice(clientes)

            # Define status com proporção realista
            sorteio_status = random.random()
            if sorteio_status < 0.86:
                status_venda = "concluida"
            elif sorteio_status < 0.94:
                status_venda = "prospecto"  # Orçamento em aberto
            else:
                status_venda = "cancelada"

            # Seleciona de 1 a 4 produtos aleatórios
            qtd_itens = random.randint(1, 4)
            prods_selecionados = random.sample([p for p, _ in produtos_obj], qtd_itens)

            valor_sem_desconto = Decimal("0.00")
            itens_venda_buffer = []

            for p_item in prods_selecionados:
                qtd_comprada = Decimal(str(random.randint(1, 3)))
                preco_unit = p_item.preco_venda
                subtotal = qtd_comprada * preco_unit
                valor_sem_desconto += subtotal

                itens_venda_buffer.append((p_item, qtd_comprada, preco_unit, subtotal))

            # Desconto comercial realista (0% a 10%)
            desconto_pct = Decimal("0.00")
            if random.random() < 0.35:
                desconto_pct = Decimal(str(random.choice([3, 5, 8, 10])))

            valor_com_desconto = valor_sem_desconto * (Decimal("1.00") - (desconto_pct / Decimal("100.00")))
            valor_com_desconto = round(valor_com_desconto, 2)

            # Escolha da Forma de Pagamento
            fp = random.choice(formas_pagto_list)
            taxa_pag = (valor_com_desconto * (fp.taxa_percentual / Decimal("100.00"))) + fp.taxa_fixa
            taxa_pag = round(taxa_pag, 2)
            valor_liquido = valor_com_desconto - taxa_pag

            venda = Venda(
                numero_venda=numero_venda_seq,
                cliente_id=cliente.id,
                vendedor_id=vendedor.id,
                valor_sem_desconto=valor_sem_desconto,
                percentual_desconto=desconto_pct,
                valor_com_desconto=valor_com_desconto,
                valor_taxa_pagamento=taxa_pag,
                valor_liquido=valor_liquido,
                status=status_venda,
                data_venda=v_data,
                observacoes=f"Pedido #{numero_venda_seq} via {fp.nome}" if status_venda != "prospecto" else "Orçamento comercial em análise"
            )
            db.add(venda)
            db.flush()

            # Salva Itens da Venda e Abate Estoque (se concluída)
            for p_item, qtd_comprada, preco_unit, subtotal in itens_venda_buffer:
                item_v = ItemVenda(
                    venda_id=venda.id,
                    produto_id=p_item.id,
                    quantidade=qtd_comprada,
                    preco_unitario=preco_unit,
                    subtotal=subtotal
                )
                db.add(item_v)

                if status_venda == "concluida":
                    # Registra saída de estoque
                    mov = MovimentacaoEstoque(
                        produto_id=p_item.id,
                        usuario_id=vendedor.id,
                        tipo_movimentacao="saida",
                        quantidade=qtd_comprada,
                        preco_unitario=preco_unit,
                        motivo=f"Venda Pedido #{numero_venda_seq}",
                        referencia_tipo="venda",
                        referencia_id=venda.id,
                        data_movimentacao=v_data
                    )
                    db.add(mov)

            # Pagamento da Venda
            vpag = VendaPagamento(
                venda_id=venda.id,
                forma_pagamento_id=fp.id,
                valor=valor_com_desconto,
                valor_taxa=taxa_pag,
                valor_liquido=valor_liquido
            )
            db.add(vpag)
            db.flush()

            # Gera Título Financeiro correspondente para vendas concluídas
            if status_venda == "concluida":
                dt_vencimento = v_data.date() + timedelta(days=fp.dias_recebimento)
                hoje_date = hoje.date()

                # Se a venda foi no passado e o prazo já passou, é pago. Se for recente, pode estar pendente.
                if dt_vencimento <= hoje_date:
                    # 94% pago no prazo, 6% em atraso (inadimplência intencional para teste)
                    if random.random() < 0.94 or (hoje_date - dt_vencimento).days < 3:
                        tit_status = "pago"
                        dt_pagto = dt_vencimento
                    else:
                        tit_status = "pendente"
                        dt_pagto = None
                else:
                    tit_status = "pendente"
                    dt_pagto = None

                db.add(FinanceiroTitulo(
                    tipo="receita",
                    descricao=f"Recebimento Venda #{numero_venda_seq} - {cliente.nome[:30]}",
                    categoria_id=cat_rec_vendas.id,
                    valor=valor_liquido,
                    data_vencimento=dt_vencimento,
                    data_pagamento=dt_pagto,
                    status=tit_status,
                    forma_pagamento_id=fp.id,
                    pessoa_id=cliente.id,
                    venda_id=venda.id,
                    observacoes=f"Venda faturada em {fp.nome}",
                    data_criacao=v_data
                ))

            numero_venda_seq += 1
        db.flush()

        # ── 6. Contas a Pagar (Despesas Operacionais e Compras) ───────────────
        print("[8/9] Gerando Despesas Fixas, Compras de Mercadorias e Contas a Pagar...")
        hoje_date = hoje.date()

        # Despesas Fixas Recorrentes (Últimos 3 meses e Próximos 2 meses)
        for offset_mes in range(-3, 3):
            mes_ref = hoje_date.month + offset_mes
            ano_ref = hoje_date.year
            while mes_ref <= 0:
                mes_ref += 12
                ano_ref -= 1
            while mes_ref > 12:
                mes_ref -= 12
                ano_ref += 1

            # 1. Aluguel da Loja & Galpão
            dt_aluguel = date(ano_ref, mes_ref, 10)
            status_aluguel = "pago" if dt_aluguel < hoje_date else "pendente"
            db.add(FinanceiroTitulo(
                tipo="despesa",
                descricao=f"Aluguel Comercial Imóvel Sede - Ref {mes_ref:02d}/{ano_ref}",
                categoria_id=cat_desp_fixas.id,
                valor=Decimal("3400.00"),
                data_vencimento=dt_aluguel,
                data_pagamento=dt_aluguel if status_aluguel == "pago" else None,
                status=status_aluguel,
                forma_pagamento_id=fp_boleto.id,
                data_criacao=datetime(ano_ref, mes_ref, 1)
            ))

            # 2. Energia Elétrica (CEMIG)
            dt_energia = date(ano_ref, mes_ref, 18)
            val_energia = Decimal(str(random.randint(780, 1150)))
            status_energia = "pago" if dt_energia < hoje_date else "pendente"
            db.add(FinanceiroTitulo(
                tipo="despesa",
                descricao=f"Energia Elétrica CEMIG - Ref {mes_ref:02d}/{ano_ref}",
                categoria_id=cat_desp_fixas.id,
                valor=val_energia,
                data_vencimento=dt_energia,
                data_pagamento=dt_energia if status_energia == "pago" else None,
                status=status_energia,
                forma_pagamento_id=fp_pix.id,
                data_criacao=datetime(ano_ref, mes_ref, 1)
            ))

            # 3. Internet Fibra Link Dedicado
            dt_net = date(ano_ref, mes_ref, 15)
            status_net = "pago" if dt_net < hoje_date else "pendente"
            db.add(FinanceiroTitulo(
                tipo="despesa",
                descricao=f"Link de Internet Fibra Dedicada 500MB - Ref {mes_ref:02d}/{ano_ref}",
                categoria_id=cat_desp_fixas.id,
                valor=Decimal("380.00"),
                data_vencimento=dt_net,
                data_pagamento=dt_net if status_net == "pago" else None,
                status=status_net,
                forma_pagamento_id=fp_pix.id,
                data_criacao=datetime(ano_ref, mes_ref, 1)
            ))

            # 4. Folha de Pagamento da Equipe
            dt_folha = date(ano_ref, mes_ref, 5)
            status_folha = "pago" if dt_folha < hoje_date else "pendente"
            db.add(FinanceiroTitulo(
                tipo="despesa",
                descricao=f"Folha de Pagamento & Encargos - Ref {mes_ref:02d}/{ano_ref}",
                categoria_id=cat_desp_folha.id,
                valor=Decimal("8900.00"),
                data_vencimento=dt_folha,
                data_pagamento=dt_folha if status_folha == "pago" else None,
                status=status_folha,
                forma_pagamento_id=fp_pix.id,
                data_criacao=datetime(ano_ref, mes_ref, 1)
            ))

        # Compras com Fornecedores (Grandes pedidos de reposição)
        pedidos_compras = [
            ("Lote de Monitores & Notebooks", fornecedores[0][0], Decimal("18500.00"), hoje_date - timedelta(days=40), "pago"),
            ("Reposição Cabos Furukawa & Patch Panels", fornecedores[1][0], Decimal("4200.00"), hoje_date - timedelta(days=20), "pago"),
            ("Lote Fontes Corsair & Gabinetes", fornecedores[2][0], Decimal("8900.00"), hoje_date - timedelta(days=5), "pendente"),  # Despesa vencida proposital
            ("Lote Placas de Vídeo RTX 4060", fornecedores[5][0], Decimal("15400.00"), hoje_date + timedelta(days=12), "pendente"),
            ("Lote Memórias Kingston & SSDs", fornecedores[6][0], Decimal("9600.00"), hoje_date + timedelta(days=25), "pendente"),
        ]

        for desc_compra, forn_obj, val_compra, dt_venc_compra, st_compra in pedidos_compras:
            db.add(FinanceiroTitulo(
                tipo="despesa",
                descricao=f"Compra NF - {desc_compra}",
                categoria_id=cat_desp_compras.id,
                valor=val_compra,
                data_vencimento=dt_venc_compra,
                data_pagamento=dt_venc_compra if st_compra == "pago" else None,
                status=st_compra,
                forma_pagamento_id=fp_boleto.id,
                pessoa_id=forn_obj.id,
                observacoes="Faturamento a prazo negociado com distribuidora",
                data_criacao=datetime.combine(dt_venc_compra - timedelta(days=15), datetime.min.time())
            ))

        # ── 7. Commit Final ───────────────────────────────────────────────────
        print("[9/9] Persistindo todos os dados com commit seguro...")
        db.commit()
        print("  [OK] Dados persistidos com sucesso!")

    except Exception as exc:
        db.rollback()
        print(f"\n[ERRO CRÍTICO] Falha ao executar o seed: {exc}")
        import traceback
        traceback.print_exc()
        raise exc
    finally:
        db.close()

    print("")
    print("==================================================================")
    print("           SEED MOCK EXECUTADO COM 100% DE SUCESSO!               ")
    print("==================================================================")
    print("")
    print("🏢 Empresa: INTELLIDATA INFORMÁTICA & AUTOMAÇÃO LTDA")
    print("👥 Equipe:  Admin + 3 Vendedores (Lucas, Camila, Rafael)")
    print("📦 Catálogo: 25 Produtos (17 Saudáveis, 5 Críticos, 3 Ruptura Total)")
    print("🛒 Vendas:   160 Pedidos com itens, descontos e pagamentos")
    print("💰 Finanças: Receitas & Despesas (Pagas, A Vencer e Inadimplência)")
    print("")
    print("Credenciais de Acesso:")
    print("  Empresa (Tenant): demo")
    print("  Administrador:    admin@demo.com    / admin123")
    print("  Vendedores:       vendedor1@demo.com / vend123")
    print("                    vendedor2@demo.com / vend123")
    print("                    vendedor3@demo.com / vend123")
    print("==================================================================")
    print("")


if __name__ == "__main__":
    run_seed()
