"""Catálogo central de permissões do sistema.

Esta é a única fonte da verdade sobre *quais permissões existem*: uma permissão só
vale alguma coisa se estiver declarada aqui e for exigida por algum endpoint —
por isso ela vive no código, e não no banco.

O que é configurável pelo cliente fica no banco de cada tenant:
  - os papéis (tabela `roles`);
  - quais permissões cada papel tem (tabela `role_permissoes`).

O papel marcado como `is_admin` ignora esta lista e passa em qualquer checagem,
inclusive nas permissões que forem criadas no futuro.
"""
from dataclasses import dataclass
from enum import Enum


class Permissao(str, Enum):
    # ── Vendas ───────────────────────────────────────────────────────────────
    VENDAS_LER = "vendas:ler"
    VENDAS_CRIAR = "vendas:criar"
    VENDAS_EDITAR = "vendas:editar"
    VENDAS_CANCELAR = "vendas:cancelar"
    VENDAS_EXCLUIR = "vendas:excluir"

    # ── Produtos & Estoque ───────────────────────────────────────────────────
    PRODUTOS_LER = "produtos:ler"
    PRODUTOS_CRIAR = "produtos:criar"
    PRODUTOS_EDITAR = "produtos:editar"
    PRODUTOS_EXCLUIR = "produtos:excluir"
    ESTOQUE_MOVIMENTAR = "estoque:movimentar"

    # ── Pessoas ──────────────────────────────────────────────────────────────
    PESSOAS_LER = "pessoas:ler"
    PESSOAS_CRIAR = "pessoas:criar"
    PESSOAS_EDITAR = "pessoas:editar"
    PESSOAS_EXCLUIR = "pessoas:excluir"

    # ── Financeiro ───────────────────────────────────────────────────────────
    FINANCEIRO_LER = "financeiro:ler"
    FINANCEIRO_CRIAR = "financeiro:criar"
    FINANCEIRO_EDITAR = "financeiro:editar"
    FINANCEIRO_EXCLUIR = "financeiro:excluir"
    FINANCEIRO_CONFIGURAR = "financeiro:configurar"

    # ── Empresa ──────────────────────────────────────────────────────────────
    EMPRESA_LER = "empresa:ler"
    EMPRESA_EDITAR = "empresa:editar"

    # ── Inteligência Artificial ──────────────────────────────────────────────
    IA_USAR = "ia:usar"
    IA_CONFIGURAR = "ia:configurar"

    # ── Administração de acessos ─────────────────────────────────────────────
    PAPEIS_GERENCIAR = "papeis:gerenciar"
    USUARIOS_LER = "usuarios:ler"
    USUARIOS_GERENCIAR = "usuarios:gerenciar"


@dataclass(frozen=True)
class PermissaoMeta:
    """Metadados de exibição usados pela tela de papéis do frontend."""
    grupo: str
    rotulo: str
    descricao: str


CATALOGO: dict[Permissao, PermissaoMeta] = {
    Permissao.VENDAS_LER: PermissaoMeta(
        "Vendas", "Visualizar vendas", "Consultar vendas, itens e pagamentos."),
    Permissao.VENDAS_CRIAR: PermissaoMeta(
        "Vendas", "Registrar venda", "Lançar novas vendas no PDV."),
    Permissao.VENDAS_EDITAR: PermissaoMeta(
        "Vendas", "Editar venda", "Alterar itens, descontos e pagamentos de uma venda."),
    Permissao.VENDAS_CANCELAR: PermissaoMeta(
        "Vendas", "Cancelar venda", "Cancelar uma venda, estornando estoque e financeiro."),
    Permissao.VENDAS_EXCLUIR: PermissaoMeta(
        "Vendas", "Excluir venda", "Remover definitivamente uma venda do sistema."),

    Permissao.PRODUTOS_LER: PermissaoMeta(
        "Produtos & Estoque", "Visualizar produtos", "Consultar catálogo, saldos e histórico."),
    Permissao.PRODUTOS_CRIAR: PermissaoMeta(
        "Produtos & Estoque", "Cadastrar produto", "Incluir novos produtos no catálogo."),
    Permissao.PRODUTOS_EDITAR: PermissaoMeta(
        "Produtos & Estoque", "Editar produto", "Alterar dados, preços e fornecedores."),
    Permissao.PRODUTOS_EXCLUIR: PermissaoMeta(
        "Produtos & Estoque", "Excluir produto", "Remover produtos do catálogo."),
    Permissao.ESTOQUE_MOVIMENTAR: PermissaoMeta(
        "Produtos & Estoque", "Movimentar estoque", "Lançar entradas e saídas manuais de estoque."),

    Permissao.PESSOAS_LER: PermissaoMeta(
        "Pessoas", "Visualizar pessoas", "Consultar clientes, fornecedores e funcionários."),
    Permissao.PESSOAS_CRIAR: PermissaoMeta(
        "Pessoas", "Cadastrar pessoa", "Incluir clientes, fornecedores e funcionários."),
    Permissao.PESSOAS_EDITAR: PermissaoMeta(
        "Pessoas", "Editar pessoa", "Alterar dados cadastrais e papel de funcionários."),
    Permissao.PESSOAS_EXCLUIR: PermissaoMeta(
        "Pessoas", "Excluir pessoa", "Remover pessoas do cadastro."),

    Permissao.FINANCEIRO_LER: PermissaoMeta(
        "Financeiro", "Visualizar financeiro", "Consultar títulos a pagar e a receber."),
    Permissao.FINANCEIRO_CRIAR: PermissaoMeta(
        "Financeiro", "Lançar título", "Criar títulos financeiros manualmente."),
    Permissao.FINANCEIRO_EDITAR: PermissaoMeta(
        "Financeiro", "Editar título", "Alterar títulos e registrar baixas/pagamentos."),
    Permissao.FINANCEIRO_EXCLUIR: PermissaoMeta(
        "Financeiro", "Excluir título", "Remover títulos financeiros."),
    Permissao.FINANCEIRO_CONFIGURAR: PermissaoMeta(
        "Financeiro", "Configurar financeiro", "Gerenciar formas de pagamento e categorias."),

    Permissao.EMPRESA_LER: PermissaoMeta(
        "Empresa", "Visualizar empresa", "Consultar os dados cadastrais da empresa."),
    Permissao.EMPRESA_EDITAR: PermissaoMeta(
        "Empresa", "Editar empresa", "Alterar os dados cadastrais da empresa."),

    Permissao.IA_USAR: PermissaoMeta(
        "Inteligência Artificial", "Usar assistente", "Conversar com o assistente e gerar análises."),
    Permissao.IA_CONFIGURAR: PermissaoMeta(
        "Inteligência Artificial", "Configurar IA", "Definir provedor, modelo e chave de API da empresa."),

    Permissao.PAPEIS_GERENCIAR: PermissaoMeta(
        "Administração", "Gerenciar papéis", "Criar papéis e definir as permissões de cada um."),
    Permissao.USUARIOS_LER: PermissaoMeta(
        "Administração", "Visualizar acessos", "Consultar quais funcionários possuem login."),
    Permissao.USUARIOS_GERENCIAR: PermissaoMeta(
        "Administração", "Gerenciar acessos", "Criar logins, redefinir senhas e bloquear acessos."),
}

# Ordem em que os grupos aparecem na tela de papéis.
ORDEM_GRUPOS = [
    "Vendas",
    "Produtos & Estoque",
    "Pessoas",
    "Financeiro",
    "Empresa",
    "Inteligência Artificial",
    "Administração",
]

TODAS_PERMISSOES: frozenset[str] = frozenset(p.value for p in Permissao)


def permissao_valida(valor: str) -> bool:
    return valor in TODAS_PERMISSOES


# ── Papéis padrão criados no provisionamento de uma nova empresa ─────────────
# "Administrador" não aparece aqui: ele é criado com is_admin=True e tem acesso
# total, inclusive às permissões que forem adicionadas em versões futuras.

PERMISSOES_VENDEDOR: list[Permissao] = [
    Permissao.VENDAS_LER,
    Permissao.VENDAS_CRIAR,
    Permissao.VENDAS_EDITAR,
    Permissao.PRODUTOS_LER,
    Permissao.PESSOAS_LER,
    Permissao.PESSOAS_CRIAR,
    Permissao.PESSOAS_EDITAR,
    Permissao.EMPRESA_LER,
    Permissao.IA_USAR,
]

PERMISSOES_CAIXA: list[Permissao] = [
    Permissao.VENDAS_LER,
    Permissao.VENDAS_CRIAR,
    Permissao.PRODUTOS_LER,
    Permissao.PESSOAS_LER,
    Permissao.EMPRESA_LER,
]

PAPEIS_PADRAO: list[tuple[str, str, bool, list[Permissao]]] = [
    ("Administrador", "Acesso total ao sistema", True, []),
    ("Vendedor", "Acesso ao catálogo, clientes e PDV", False, PERMISSOES_VENDEDOR),
    ("Caixa", "Operação de frente de caixa", False, PERMISSOES_CAIXA),
]
