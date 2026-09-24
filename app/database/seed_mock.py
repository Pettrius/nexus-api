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

import contextlib
import random
import unicodedata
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

# Reaproveita as regras da API (parcelamento e desconto) para a base nascer
# com dados idênticos aos que o sistema geraria na tela.
from app.modules.vendas.service import _calcular_desconto, _centavos, _gerar_titulos_financeiros_venda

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


# ── Configuração Temporal Exclusiva para o Ano de 2026 ──────────────────────────
# Todos os dados gerados (vendas, estoque, pagamentos, clientes) pertencem estritamente a 2026.
ANO_BASE = 2026
DATA_REFERENCIA = datetime(2026, 9, 23, 19, 0, 0)
DATA_INICIO_ANO = datetime(2026, 1, 2, 8, 30, 0)
DATA_FIM_ANO = datetime(2026, 12, 31, 23, 59, 59)

# Volume da base: proporções realistas para PME de tecnologia com quase 9 meses de operação em 2026
TOTAL_CLIENTES = 130
TOTAL_PRODUTOS = 70
TOTAL_VENDAS = 380  # Média de ~42 vendas/mês (1 a 2 pedidos/dia útil)
MESES_DE_HISTORICO = 9  # Janeiro a Setembro de 2026

_PRIMEIROS_NOMES = [
    "Ana", "Bruno", "Carla", "Daniel", "Eduarda", "Felipe", "Gabriela", "Henrique",
    "Isabela", "João", "Larissa", "Marcelo", "Natália", "Otávio", "Patrícia",
    "Rafael", "Sabrina", "Thiago", "Vanessa", "William", "Beatriz", "Caio",
    "Débora", "Everton", "Fernanda", "Gustavo", "Helena", "Igor", "Juliana", "Leandro",
]

_SOBRENOMES = [
    "Almeida", "Barbosa", "Cardoso", "Dias", "Esteves", "Ferreira", "Gonçalves",
    "Henriques", "Ibrahim", "Junqueira", "Lacerda", "Machado", "Nogueira", "Oliveira",
    "Pereira", "Quintão", "Ribeiro", "Santos", "Teixeira", "Vasconcelos",
]

_RAMOS_PJ = [
    ("Mercado", "compras"), ("Padaria", "contato"), ("Auto Center", "financeiro"),
    ("Papelaria", "vendas"), ("Farmácia", "compras"), ("Lanchonete", "contato"),
    ("Construtora", "suprimentos"), ("Transportadora", "financeiro"),
    ("Consultório Odontológico", "adm"), ("Pet Shop", "contato"),
    ("Salão de Beleza", "contato"), ("Academia", "adm"), ("Hotel", "reservas"),
    ("Gráfica", "orcamentos"), ("Lavanderia", "contato"),
]

_MARCAS_PJ = [
    "São Jorge", "Bom Preço", "Primavera", "Central", "Horizonte", "Aliança",
    "Serra Verde", "Mantiqueira", "Vale do Sapucaí", "Estrela", "Bandeirantes",
    "Progresso", "Ouro Fino", "Minas Sul", "Monte Belo",
]

_CIDADES = [
    ("Santa Rita do Sapucaí", "MG"), ("Itajubá", "MG"), ("Pouso Alegre", "MG"),
    ("Varginha", "MG"), ("Alfenas", "MG"), ("Poços de Caldas", "MG"),
    ("Campinas", "SP"), ("São Paulo", "SP"), ("Ribeirão Preto", "SP"),
    ("São José dos Campos", "SP"),
]

_BAIRROS = [
    "Centro", "Jardim Alvorada", "Vila Rica", "Santa Luzia", "Boa Vista",
    "São Sebastião", "Jardim Europa", "Vila Nova", "Parque Industrial", "Bela Vista",
]

_LOGRADOUROS = [
    "Rua das Acácias", "Avenida Brasil", "Rua Coronel Nogueira", "Avenida Getúlio Vargas",
    "Rua São João", "Rua Sete de Setembro", "Avenida das Nações", "Rua Minas Gerais",
    "Rua Prudente de Morais", "Avenida Presidente Vargas",
]

# Peças para gerar catálogo: (familia, marcas, modelos, custo base, margem)
_FAMILIAS_PRODUTO = [
    ("Monitor", ["LG", "Samsung", "AOC", "Philips"], ['21.5"', '23.8"', '27"', '32"'], 620.0, 1.55, 4),
    ("SSD", ["Kingston", "Crucial", "WD", "Sandisk"], ["240GB", "480GB", "1TB", "2TB"], 180.0, 1.6, 6),
    ("Memória DDR4", ["Kingston", "Corsair", "XPG"], ["8GB 2666MHz", "16GB 3200MHz", "32GB 3600MHz"], 160.0, 1.7, 6),
    ("Fonte ATX", ["Corsair", "Cooler Master", "Redragon"], ["500W", "650W 80 Plus", "750W Modular"], 240.0, 1.6, 2),
    ("Impressora", ["Epson", "HP", "Brother"], ["Multifuncional", "Laser Mono", "Tanque de Tinta"], 780.0, 1.5, 0),
    ("Nobreak", ["APC", "SMS", "Ragtech"], ["700VA", "1200VA", "1500VA Senoidal"], 520.0, 1.55, 2),
    ("Roteador", ["TP-Link", "Intelbras", "Mercusys"], ["AC1200", "AX1800 Wi-Fi 6", "Mesh 2 unidades"], 210.0, 1.65, 1),
    ("Cabo de Rede", ["Furukawa", "Nexans", "Intelbras"], ["Cat5e 10m", "Cat6 20m", "Cat6 50m"], 45.0, 1.9, 1),
    ("Headset", ["HyperX", "Logitech", "JBL"], ["Stereo", "7.1 USB", "Bluetooth"], 190.0, 1.7, 3),
    ("Webcam", ["Logitech", "Multilaser", "Intelbras"], ["HD 720p", "Full HD 1080p", "4K"], 160.0, 1.75, 3),
]


def _sem_acento(texto: str) -> str:
    """Domínio de e-mail não tem acento nem espaço."""
    normalizado = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in normalizado if c.isalnum())


def _documentos_unicos(gerador, quantidade: int) -> list[str]:
    """CPF/CNPJ repetido quebra o cadastro: garante que cada um sai uma vez só."""
    vistos: set[str] = set()
    while len(vistos) < quantidade:
        vistos.add(gerador())
    return list(vistos)


def _endereco_aleatorio() -> dict:
    cidade, uf = random.choice(_CIDADES)
    return {
        "cep": f"{random.randint(10000, 99999)}{random.randint(100, 999)}",
        "logradouro": random.choice(_LOGRADOUROS),
        "numero": str(random.randint(10, 1990)),
        "bairro": random.choice(_BAIRROS),
        "cidade": cidade,
        "uf": uf,
    }


def _clientes_gerados(quantidade: int) -> list[tuple]:
    """Completa a carteira de clientes no mesmo formato de CLIENTES_DADOS."""
    if quantidade <= 0:
        return []

    gerados = []
    docs_pf = _documentos_unicos(_gen_cpf, quantidade)
    docs_pj = _documentos_unicos(_gen_cnpj, quantidade)

    for indice in range(quantidade):
        cidade, uf = random.choice(_CIDADES)
        # Dois terços pessoa física, como na maioria das lojas de balcão.
        if random.random() < 0.66:
            nome = f"{random.choice(_PRIMEIROS_NOMES)} {random.choice(_SOBRENOMES)} {random.choice(_SOBRENOMES)}"
            partes = [_sem_acento(parte) for parte in nome.lower().split()]
            email = f"{partes[0]}.{partes[-1]}{random.randint(1, 99)}@gmail.com"
            gerados.append((nome, docs_pf[indice], email, _telefone_aleatorio(), cidade, uf, True))
        else:
            ramo, prefixo = random.choice(_RAMOS_PJ)
            nome = f"{ramo} {random.choice(_MARCAS_PJ)}"
            dominio = _sem_acento(nome.lower())[:18]
            gerados.append((nome, docs_pj[indice], f"{prefixo}@{dominio}.com.br",
                            _telefone_aleatorio(), cidade, uf, False))

    return gerados


def _telefone_aleatorio() -> str:
    ddd = random.choice(["35", "11", "19", "31", "12"])
    return f"{ddd}9{random.randint(10000000, 99999999)}"


def _produtos_gerados(quantidade: int, total_fornecedores: int) -> list[tuple]:
    """Completa o catálogo no mesmo formato de PRODUTOS_CATALOGO."""
    if quantidade <= 0:
        return []

    combinacoes = [
        (familia, marca, modelo, custo, margem, forn)
        for familia, marcas, modelos, custo, margem, forn in _FAMILIAS_PRODUTO
        for marca in marcas
        for modelo in modelos
    ]
    random.shuffle(combinacoes)

    gerados = []
    for indice, (familia, marca, modelo, custo_base, margem, forn) in enumerate(combinacoes[:quantidade]):
        custo = round(custo_base * random.uniform(0.85, 1.45), 2)
        venda = round(custo * margem, 2)
        minimo = float(random.choice([2, 3, 4, 5, 8]))
        # Um em cada oito nasce em ruptura, para a tela de estoque ter o que mostrar.
        saldo = 0.0 if indice % 8 == 0 else float(random.randint(4, 60))
        sku = f"{familia[:3].upper()}-{marca[:3].upper()}-{indice:03d}"
        nome = f"{familia} {marca} {modelo}"
        descricao = f"{familia} {marca} {modelo} com garantia de 12 meses do fabricante"
        gerados.append((nome, sku, custo, venda, minimo, saldo, descricao, forn % total_fornecedores))

    return gerados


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
        cat_desp_compras = CategoriaFinanceira(nome="Compras de Mercadorias / Estoque", tipo="despesa",
                                               descricao="Pagamentos a fornecedores de produtos",
                                               # entra no CMV, não nas despesas do resultado
                                               custo_mercadoria=True)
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
            ativo=True,
            data_cadastro=DATA_INICIO_ANO,
        )
        db.add(p_admin)
        db.flush()
        db.add(Usuario(
            pessoa_id=p_admin.id,
            email="admin@demo.com",
            senha_hash=hash_password("admin123"),
            ativo=True,
            ultimo_login=datetime(ANO_BASE, 9, 23, 17, 30, 0),
            data_cadastro=DATA_INICIO_ANO,
        ))

        # Financeiro (o papel existia sem ninguém para exercitá-lo)
        p_fin = Pessoa(
            nome="Renata Lopes Financeiro",
            cpf_cnpj=_gen_cpf(),
            email="financeiro@demo.com",
            telefone="35998877665",
            is_funcionario=True,
            role_id=role_financeiro.id,
            ativo=True,
            data_cadastro=DATA_INICIO_ANO,
            **_endereco_aleatorio(),
        )
        db.add(p_fin)
        db.flush()
        db.add(Usuario(
            pessoa_id=p_fin.id,
            email="financeiro@demo.com",
            senha_hash=hash_password("fin123"),
            ativo=True,
            ultimo_login=datetime(ANO_BASE, 9, 23, 16, 45, 0),
            data_cadastro=DATA_INICIO_ANO,
        ))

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
                ativo=True,
                data_cadastro=DATA_INICIO_ANO,
            )
            db.add(p_vend)
            db.flush()
            db.add(Usuario(
                pessoa_id=p_vend.id,
                email=v_email,
                senha_hash=hash_password("vend123"),
                ativo=True,
                ultimo_login=datetime(ANO_BASE, 9, 23, 18, 10, 0),
                data_cadastro=DATA_INICIO_ANO,
            ))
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
                ativo=True,
                data_cadastro=DATA_INICIO_ANO,
                **_endereco_aleatorio(),
            )
            db.add(forn)
            fornecedores.append((forn, f_prazo, f_obs))
        db.flush()

        # Clientes: os escritos à mão mais os gerados, até fechar o volume.
        clientes = []
        carteira = CLIENTES_DADOS + _clientes_gerados(TOTAL_CLIENTES - len(CLIENTES_DADOS))
        for indice, (c_nome, c_doc, c_email, c_tel, c_cid, c_uf, _c_is_pf) in enumerate(carteira):
            endereco = _endereco_aleatorio()
            endereco["cidade"], endereco["uf"] = c_cid, c_uf
            # Cadastro de clientes distribuído de forma realista ao longo de 2026
            dt_cad_cli = _random_date(DATA_INICIO_ANO, DATA_REFERENCIA)
            cli = Pessoa(
                nome=c_nome,
                cpf_cnpj=c_doc,
                email=c_email,
                telefone=c_tel,
                is_cliente=True,
                # Um punhado de inativos: o filtro de situação precisa ter o que filtrar.
                ativo=indice % 17 != 0,
                data_cadastro=dt_cad_cli,
                **endereco,
            )
            db.add(cli)
            clientes.append(cli)
        db.flush()
        clientes_ativos = [c for c in clientes if c.ativo]
        print(f"  [OK] {len(clientes)} clientes e {len(fornecedores)} fornecedores cadastrados.")

        # ── 3. Catálogo de Produtos e Cotações com Fornecedores ───────────────
        print("[5/9] Cadastrando Catálogo de Produtos, Saldos e Vínculos com Fornecedores...")
        produtos_obj = []
        catalogo = PRODUTOS_CATALOGO + _produtos_gerados(
            TOTAL_PRODUTOS - len(PRODUTOS_CATALOGO), len(fornecedores)
        )
        for p_nome, p_sku, p_custo, p_venda, p_min, p_saldo, p_desc, forn_idx in catalogo:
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
                ativo=True,
                data_cadastro=DATA_INICIO_ANO,
            )
            db.add(prod)
            produtos_obj.append((prod, forn_idx))
        db.flush()
        print(f"  [OK] {len(produtos_obj)} produtos no catálogo.")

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

        # ── 4. Estoque inicial e histórico de movimentações em 2026 ───────────
        print("[6/9] Registrando entradas de estoque e reposições de 2026...")
        inicio_periodo = DATA_INICIO_ANO
        hoje = DATA_REFERENCIA

        # Saldo corrente por produto: o estoque final tem que fechar com o
        # histórico de movimentações, senão o extrato do produto mente.
        saldo: dict[int, Decimal] = {}
        for prod, _ in produtos_obj:
            entrada_inicial = Decimal(str(random.randint(40, 160)))
            db.add(MovimentacaoEstoque(
                produto_id=prod.id,
                usuario_id=p_admin.id,
                tipo_movimentacao="entrada",
                quantidade=entrada_inicial,
                preco_unitario=prod.preco_custo,
                motivo="Estoque inicial 2026 / aquisição de lote",
                data_movimentacao=inicio_periodo,
            ))
            saldo[prod.id] = entrada_inicial

        # Nem todo item é reposto: ponta de estoque e descontinuado existem, e
        # são eles que vão aparecer como crítico/ruptura no fim do período.
        sem_reposicao = {
            prod.id for prod, _ in random.sample(produtos_obj, k=max(1, len(produtos_obj) // 5))
        }
        db.flush()

        # ── 5. Vendas distribuídas exclusivamente em 2026 ─────────────────────
        print(f"[7/9] Simulando {TOTAL_VENDAS} vendas distribuídas de 02/01/2026 a 23/09/2026...")
        # Em ordem cronológica: todas as vendas ocorrem estritamente em 2026
        datas_das_vendas = sorted(_random_date(inicio_periodo, hoje) for _ in range(TOTAL_VENDAS))

        numero_venda_seq = 1001
        por_status = {"concluida": 0, "prospecto": 0, "cancelada": 0}
        mes_corrente = None

        for v_data in datas_das_vendas:
            # Reposição no começo de cada mês do que ficou abaixo do mínimo.
            if mes_corrente != (v_data.year, v_data.month):
                mes_corrente = (v_data.year, v_data.month)
                data_reposicao = datetime(v_data.year, v_data.month, 1, 9, 0, 0)
                for prod, _ in produtos_obj:
                    if prod.id in sem_reposicao:
                        continue
                    if saldo[prod.id] > prod.estoque_minimo or random.random() > 0.7:
                        continue
                    reposicao = Decimal(str(random.randint(20, 60)))
                    db.add(MovimentacaoEstoque(
                        produto_id=prod.id,
                        usuario_id=p_admin.id,
                        tipo_movimentacao="entrada",
                        quantidade=reposicao,
                        preco_unitario=prod.preco_custo,
                        motivo="Reposição de estoque",
                        data_movimentacao=data_reposicao,
                    ))
                    saldo[prod.id] += reposicao

            vendedor = random.choice(vendedores)
            cliente = random.choice(clientes_ativos)

            sorteio = random.random()
            if sorteio < 0.84:
                status_venda = "concluida"
            elif sorteio < 0.93:
                status_venda = "prospecto"  # orçamento em aberto
            else:
                status_venda = "cancelada"

            # Itens: só entra o que o estoque do dia comporta.
            itens_buffer = []
            subtotal = Decimal("0.00")
            for prod in random.sample([p for p, _ in produtos_obj], random.randint(1, 4)):
                quantidade = Decimal(str(random.randint(1, 3)))
                if status_venda == "concluida" and saldo[prod.id] < quantidade:
                    continue
                itens_buffer.append((prod, quantidade, prod.preco_venda))
                subtotal += quantidade * prod.preco_venda
                if status_venda == "concluida":
                    saldo[prod.id] -= quantidade

            if not itens_buffer:
                continue  # tudo em ruptura naquele dia

            # Desconto comercial: parte em percentual, parte em reais — os dois
            # caminhos existem na tela e os dois precisam aparecer na base.
            desconto_tipo, percentual, desconto_reais = "percentual", Decimal("0"), Decimal("0")
            if random.random() < 0.38:
                if random.random() < 0.5:
                    percentual = Decimal(str(random.choice([3, 5, 8, 10])))
                else:
                    desconto_tipo = "valor"
                    teto = (subtotal * Decimal("0.2")).quantize(Decimal("0.01"))
                    desconto_reais = min(Decimal(str(random.choice([10, 25, 50, 100]))), teto)

            desconto, percentual_efetivo = _calcular_desconto(subtotal, desconto_tipo, percentual, desconto_reais)
            total = _centavos(subtotal - desconto)

            # Uma forma de pagamento, às vezes duas (venda dividida no caixa).
            formas_da_venda = [random.choice(formas_pagto_list)]
            if random.random() < 0.15:
                formas_da_venda.append(random.choice(formas_pagto_list))

            valores = [(total / len(formas_da_venda)).quantize(Decimal("0.01")) for _ in formas_da_venda]
            valores[0] += total - sum(valores)  # a sobra dos centavos fica na primeira

            pagamentos_buffer = []
            taxa_total = Decimal("0.00")
            for forma, valor_pago in zip(formas_da_venda, valores, strict=True):
                taxa = _centavos(valor_pago * forma.taxa_percentual / Decimal("100") + forma.taxa_fixa)
                taxa_total += taxa
                pagamentos_buffer.append((forma, valor_pago, taxa))

            venda = Venda(
                numero_venda=numero_venda_seq,
                cliente_id=cliente.id,
                vendedor_id=vendedor.id,
                valor_sem_desconto=subtotal,
                desconto_tipo=desconto_tipo,
                desconto_valor=desconto_reais,
                percentual_desconto=percentual_efetivo,
                valor_com_desconto=total,
                valor_taxa_pagamento=taxa_total,
                valor_liquido=total - taxa_total,
                status=status_venda,
                data_venda=v_data,
                observacoes=(
                    "Orçamento comercial em análise" if status_venda == "prospecto"
                    else f"Pedido #{numero_venda_seq} via {formas_da_venda[0].nome}"
                ),
            )
            db.add(venda)
            db.flush()

            for prod, quantidade, preco in itens_buffer:
                db.add(ItemVenda(
                    venda_id=venda.id,
                    produto_id=prod.id,
                    quantidade=quantidade,
                    preco_unitario=preco,
                    subtotal=quantidade * preco,
                ))
                if status_venda == "concluida":
                    db.add(MovimentacaoEstoque(
                        produto_id=prod.id,
                        usuario_id=vendedor.id,
                        tipo_movimentacao="saida",
                        quantidade=quantidade,
                        preco_unitario=preco,
                        motivo=f"Venda pedido #{numero_venda_seq}",
                        referencia_tipo="venda",
                        referencia_id=venda.id,
                        data_movimentacao=v_data,
                    ))

            pagamentos_venda = []
            for forma, valor_pago, taxa in pagamentos_buffer:
                pagamento = VendaPagamento(
                    venda_id=venda.id,
                    forma_pagamento_id=forma.id,
                    valor=valor_pago,
                    valor_taxa=taxa,
                    valor_liquido=valor_pago - taxa,
                )
                db.add(pagamento)
                pagamentos_venda.append(pagamento)
            db.flush()

            if status_venda == "concluida":
                # Gera títulos financeiros idênticos às regras de tela
                _gerar_titulos_financeiros_venda(db, venda, pagamentos_venda)

                # Garante que nenhuma parcela ultrapasse o final de 2026
                novos_titulos = db.query(FinanceiroTitulo).filter(FinanceiroTitulo.venda_id == venda.id).all()
                for t in novos_titulos:
                    if t.data_vencimento.year > ANO_BASE:
                        t.data_vencimento = date(ANO_BASE, 12, random.randint(20, 30))
                    if t.data_pagamento and t.data_pagamento.year > ANO_BASE:
                        t.data_pagamento = date(ANO_BASE, 12, random.randint(20, 30))

            por_status[status_venda] += 1
            numero_venda_seq += 1
        db.flush()

        # Ajustes de inventário (perda, avaria) em setembro de 2026:
        # 1. Alguns itens em ruptura total (saldo = 0)
        candidatos_ruptura = [p for p, _ in produtos_obj if saldo[p.id] > 0]
        for prod in random.sample(candidatos_ruptura, k=min(4, len(candidatos_ruptura))):
            db.add(MovimentacaoEstoque(
                produto_id=prod.id,
                usuario_id=p_admin.id,
                tipo_movimentacao="saida",
                quantidade=saldo[prod.id],
                preco_unitario=prod.preco_custo,
                motivo="Ajuste de inventário / ruptura / avaria",
                data_movimentacao=hoje - timedelta(days=random.randint(2, 18)),
            ))
            saldo[prod.id] = Decimal("0")

        # 2. Alguns itens em estoque crítico (1 <= saldo <= estoque_minimo) para a tela e IA emitirem alertas
        candidatos_criticos = [p for p, _ in produtos_obj if saldo[p.id] > p.estoque_minimo]
        for prod in random.sample(candidatos_criticos, k=min(5, len(candidatos_criticos))):
            saldo_alvo = Decimal(str(max(1, int(prod.estoque_minimo) - 1)))
            qtd_saida = saldo[prod.id] - saldo_alvo
            if qtd_saida > 0:
                db.add(MovimentacaoEstoque(
                    produto_id=prod.id,
                    usuario_id=p_admin.id,
                    tipo_movimentacao="saida",
                    quantidade=qtd_saida,
                    preco_unitario=prod.preco_custo,
                    motivo="Consumo interno / garantia / reserva técnica",
                    data_movimentacao=hoje - timedelta(days=random.randint(1, 8)),
                ))
                saldo[prod.id] = saldo_alvo

        # Estoque final = entradas - saídas, produto a produto.
        for prod, _ in produtos_obj:
            prod.saldo_atual = saldo[prod.id]

        # Liquidação dos recebimentos de 2026:
        # Passado (antes de 23/09): 95% pagos normalmente, 5% pendentes (inadimplência recente)
        # Futuro (23/09 em diante): pendentes (projeção saudável de fluxo de caixa)
        hoje_date = hoje.date()
        titulos_de_venda = db.query(FinanceiroTitulo).filter(FinanceiroTitulo.venda_id.is_not(None)).all()
        for titulo in titulos_de_venda:
            titulo.categoria_id = cat_rec_vendas.id
            if titulo.data_vencimento < hoje_date:
                if random.random() < 0.95:
                    titulo.status = "pago"
                    atraso = timedelta(days=random.randint(0, 3))
                    titulo.data_pagamento = min(titulo.data_vencimento + atraso, hoje_date)
                else:
                    # Inadimplência recente realista em aberto
                    titulo.status = "pendente"
                    titulo.data_pagamento = None
            else:
                # Títulos a vencer nos próximos meses de 2026
                titulo.status = "pendente"
                titulo.data_pagamento = None
        db.flush()
        print(f"  [OK] {sum(por_status.values())} vendas "
              f"({por_status['concluida']} concluídas, {por_status['prospecto']} orçamentos, "
              f"{por_status['cancelada']} canceladas) e {len(titulos_de_venda)} títulos de recebimento.")

        # ── 6. Contas a Pagar em 2026 (Despesas Operacionais e Compras) ───────
        print("[8/9] Gerando Despesas Fixas e Compras de Mercadorias estritamente em 2026...")

        # Despesas fixas mês a mês para todos os 12 meses de 2026
        for mes_ref in range(1, 13):
            # 1. Aluguel da Loja & Galpão (R$ 3.400,00) - todo dia 10
            dt_aluguel = date(ANO_BASE, mes_ref, 10)
            status_aluguel = "pago" if dt_aluguel < hoje_date else "pendente"
            db.add(FinanceiroTitulo(
                tipo="despesa",
                descricao=f"Aluguel Comercial Imóvel Sede - Ref {mes_ref:02d}/{ANO_BASE}",
                categoria_id=cat_desp_fixas.id,
                valor=Decimal("3400.00"),
                data_vencimento=dt_aluguel,
                data_pagamento=dt_aluguel if status_aluguel == "pago" else None,
                status=status_aluguel,
                forma_pagamento_id=fp_boleto.id,
                data_criacao=datetime(ANO_BASE, mes_ref, 1, 8, 0, 0)
            ))

            # 2. Energia Elétrica (CEMIG) - todo dia 18
            dt_energia = date(ANO_BASE, mes_ref, 18)
            val_energia = Decimal(str(random.randint(780, 1150)))
            if mes_ref == 9:
                # Setembro/2026: conta de luz recente deixada em aberto para teste de alerta
                status_energia = "pendente"
                dt_pag_energia = None
            else:
                status_energia = "pago" if dt_energia < hoje_date else "pendente"
                dt_pag_energia = dt_energia if status_energia == "pago" else None

            db.add(FinanceiroTitulo(
                tipo="despesa",
                descricao=f"Energia Elétrica CEMIG - Ref {mes_ref:02d}/{ANO_BASE}",
                categoria_id=cat_desp_fixas.id,
                valor=val_energia,
                data_vencimento=dt_energia,
                data_pagamento=dt_pag_energia,
                status=status_energia,
                forma_pagamento_id=fp_pix.id,
                data_criacao=datetime(ANO_BASE, mes_ref, 1, 8, 0, 0)
            ))

            # 3. Internet Fibra Link Dedicado (R$ 380,00) - todo dia 15
            dt_net = date(ANO_BASE, mes_ref, 15)
            status_net = "pago" if dt_net < hoje_date else "pendente"
            db.add(FinanceiroTitulo(
                tipo="despesa",
                descricao=f"Link de Internet Fibra Dedicada 500MB - Ref {mes_ref:02d}/{ANO_BASE}",
                categoria_id=cat_desp_fixas.id,
                valor=Decimal("380.00"),
                data_vencimento=dt_net,
                data_pagamento=dt_net if status_net == "pago" else None,
                status=status_net,
                forma_pagamento_id=fp_pix.id,
                data_criacao=datetime(ANO_BASE, mes_ref, 1, 8, 0, 0)
            ))

            # 4. Folha de Pagamento da Equipe (R$ 8.900,00) - todo dia 5
            dt_folha = date(ANO_BASE, mes_ref, 5)
            status_folha = "pago" if dt_folha < hoje_date else "pendente"
            db.add(FinanceiroTitulo(
                tipo="despesa",
                descricao=f"Folha de Pagamento & Encargos - Ref {mes_ref:02d}/{ANO_BASE}",
                categoria_id=cat_desp_folha.id,
                valor=Decimal("8900.00"),
                data_vencimento=dt_folha,
                data_pagamento=dt_folha if status_folha == "pago" else None,
                status=status_folha,
                forma_pagamento_id=fp_pix.id,
                data_criacao=datetime(ANO_BASE, mes_ref, 1, 8, 0, 0)
            ))

        # Compras com Fornecedores (Grandes lotes distribuídos exclusivamente em 2026)
        pedidos_compras = [
            ("Lote Inicial Monitores Dell & Notebooks Vostro", fornecedores[0][0], Decimal("22500.00"), date(2026, 2, 12), "pago"),
            ("Reposição Cabos Furukawa & Conectividade Cat6", fornecedores[1][0], Decimal("4600.00"), date(2026, 4, 18), "pago"),
            ("Lote Gabinetes NZXT, Fontes Corsair & Water Coolers", fornecedores[2][0], Decimal("11200.00"), date(2026, 6, 20), "pago"),
            ("Reposição Periféricos Logitech & Headsets HyperX", fornecedores[3][0], Decimal("8900.00"), date(2026, 7, 28), "pago"),
            ("Lote Roteadores Mesh Wi-Fi 6 & Switches TP-Link", fornecedores[4][0], Decimal("6400.00"), date(2026, 8, 25), "pago"),
            ("Lote Emergencial Fontes & Componentes MicroPower", fornecedores[2][0], Decimal("5800.00"), date(2026, 9, 18), "pendente"),
            ("Lote Placas de Vídeo RTX 4060 & GPUs GamerPro", fornecedores[5][0], Decimal("15400.00"), date(2026, 10, 15), "pendente"),
            ("Lote Memórias Kingston Fury & SSDs NVMe Silicon Minas", fornecedores[6][0], Decimal("9600.00"), date(2026, 11, 10), "pendente"),
            ("Renovação Cadeiras Ergonômicas ErgoChair Pro", fornecedores[7][0], Decimal("7200.00"), date(2026, 12, 5), "pendente"),
        ]

        for desc_compra, forn_obj, val_compra, dt_venc_compra, st_compra in pedidos_compras:
            dt_criacao = datetime.combine(dt_venc_compra - timedelta(days=15), datetime.min.time())
            if dt_criacao.year < ANO_BASE:
                dt_criacao = datetime(ANO_BASE, 1, 5, 9, 0, 0)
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
                observacoes="Faturamento a prazo negociado com distribuidora homologada",
                data_criacao=dt_criacao
            ))

        # ── 7. Commit Final e Validação de Calendário 2026 ────────────────────
        print("[9/9] Persistindo todos os dados e auditando integridade de 2026...")
        db.commit()
        print("  [OK] Dados persistidos com sucesso!")

        # Validação estrita: confere que absolutamente nenhuma data saiu de 2026
        from sqlalchemy import extract
        titulos_fora_2026 = db.query(FinanceiroTitulo).filter(
            (extract("year", FinanceiroTitulo.data_vencimento) != 2026) |
            (FinanceiroTitulo.data_pagamento.is_not(None) & (extract("year", FinanceiroTitulo.data_pagamento) != 2026))
        ).count()
        vendas_fora_2026 = db.query(Venda).filter(extract("year", Venda.data_venda) != 2026).count()
        movs_fora_2026 = db.query(MovimentacaoEstoque).filter(extract("year", MovimentacaoEstoque.data_movimentacao) != 2026).count()

        if titulos_fora_2026 > 0 or vendas_fora_2026 > 0 or movs_fora_2026 > 0:
            raise ValueError(f"Inconsistência de calendário: títulos={titulos_fora_2026}, vendas={vendas_fora_2026}, movs={movs_fora_2026} fora de 2026!")

        from sqlalchemy import func
        total_faturado = db.query(func.sum(Venda.valor_com_desconto)).filter(Venda.status == "concluida").scalar() or Decimal("0")
        total_recebido = db.query(func.sum(FinanceiroTitulo.valor)).filter(FinanceiroTitulo.tipo == "receita", FinanceiroTitulo.status == "pago").scalar() or Decimal("0")
        total_a_receber = db.query(func.sum(FinanceiroTitulo.valor)).filter(FinanceiroTitulo.tipo == "receita", FinanceiroTitulo.status == "pendente").scalar() or Decimal("0")
        total_despesas_pagas = db.query(func.sum(FinanceiroTitulo.valor)).filter(FinanceiroTitulo.tipo == "despesa", FinanceiroTitulo.status == "pago").scalar() or Decimal("0")
        total_despesas_pendentes = db.query(func.sum(FinanceiroTitulo.valor)).filter(FinanceiroTitulo.tipo == "despesa", FinanceiroTitulo.status == "pendente").scalar() or Decimal("0")

        resumo = {
            "pessoas": db.query(Pessoa).count(),
            "produtos": db.query(Produto).count(),
            "produtos_criticos": db.query(Produto).filter(Produto.saldo_atual <= Produto.estoque_minimo, Produto.saldo_atual > 0).count(),
            "produtos_ruptura": db.query(Produto).filter(Produto.saldo_atual == 0).count(),
            "vendas": db.query(Venda).count(),
            "vendas_concluidas": por_status["concluida"],
            "titulos": db.query(FinanceiroTitulo).count(),
            "vencidos": db.query(FinanceiroTitulo).filter(
                FinanceiroTitulo.status == "pendente",
                FinanceiroTitulo.data_vencimento < hoje_date,
            ).count(),
            "movimentacoes": db.query(MovimentacaoEstoque).count(),
            "faturado": total_faturado,
            "recebido": total_recebido,
            "a_receber": total_a_receber,
            "despesas_pagas": total_despesas_pagas,
            "despesas_pendentes": total_despesas_pendentes,
        }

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
    print("       SEED MODELO 2026 EXECUTADO COM 100% DE SUCESSO!            ")
    print("==================================================================")
    print("")
    print("  Empresa:     INTELLIDATA INFORMÁTICA & AUTOMAÇÃO LTDA")
    print("  Período:     02/01/2026 a 23/09/2026 (Projeções até 31/12/2026)")
    print("  Auditoria:   100% dos dados gerados pertencem estritamente a 2026")
    print("")
    print("  -- Comercial & Vendas ------------------------------------------")
    print(f"  Total Vendas:       {resumo['vendas']} pedidos ({resumo['vendas_concluidas']} concluídas)")
    print(f"  Faturamento Bruto:  R$ {resumo['faturado']:,.2f}")
    if resumo['vendas_concluidas'] > 0:
        ticket_medio = resumo['faturado'] / Decimal(str(resumo['vendas_concluidas']))
        print(f"  Ticket Médio:       R$ {ticket_medio:,.2f}")
    print("")
    print("  -- Finanças & Fluxo de Caixa -----------------------------------")
    print(f"  Recebimentos Pagos:     R$ {resumo['recebido']:,.2f}")
    print(f"  Recebíveis Futuros:     R$ {resumo['a_receber']:,.2f} (a vencer em 2026)")
    print(f"  Títulos Vencidos:       {resumo['vencidos']} pendentes de cobrança recente")
    print(f"  Despesas Fixas/Compras: R$ {resumo['despesas_pagas']:,.2f} pagas | R$ {resumo['despesas_pendentes']:,.2f} a pagar")
    print("")
    print("  -- Estoque & Catálogo ------------------------------------------")
    print(f"  Produtos Cadastrados:   {resumo['produtos']} itens")
    print(f"  Estoque Crítico:        {resumo['produtos_criticos']} itens no mínimo ou abaixo")
    print(f"  Ruptura Total:          {resumo['produtos_ruptura']} itens com saldo zero")
    print(f"  Movimentações:          {resumo['movimentacoes']} registros de kardex")
    print("")
    print("  -- Pessoas & Equipe --------------------------------------------")
    print(f"  Pessoas Cadastradas:    {resumo['pessoas']} (clientes, fornecedores, time)")
    print("")
    print("Credenciais de Demonstração:")
    print("  Empresa (Tenant): demo")
    print("  Administrador:    admin@demo.com      / admin123")
    print("  Financeiro:       financeiro@demo.com / fin123")
    print("  Vendedores:       vendedor1@demo.com  / vend123")
    print("                    vendedor2@demo.com  / vend123")
    print("                    vendedor3@demo.com  / vend123")
    print("==================================================================")
    print("")


if __name__ == "__main__":
    import sys
    if sys.platform == "win32":
        # Console do Windows em cp1252: sem isto os acentos do relatório final quebram.
        with contextlib.suppress(Exception):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    run_seed()
