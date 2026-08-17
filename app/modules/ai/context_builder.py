from decimal import Decimal
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.modules.financeiros.models import FinanceiroTitulo
from app.modules.pessoas.models import Pessoa
from app.modules.produtos.models import Produto
from app.modules.vendas.models import Venda, ItemVenda


def extract_tenant_business_context(db: Session, prompt: str) -> str:
    """Consulta o banco de dados do tenant e compõe um contexto factual detalhado em tempo real."""
    prompt_lower = prompt.lower()
    secoes_contexto = []

    # ── 1. Resumo Geral do Negócio (Sempre presente) ────────────────────────
    try:
        total_clientes = db.scalar(
            select(func.count(Pessoa.id)).where(Pessoa.is_cliente.is_(True), Pessoa.ativo.is_(True))
        ) or 0
        total_produtos = db.scalar(
            select(func.count(Produto.id)).where(Produto.ativo.is_(True))
        ) or 0
        produtos_criticos_count = db.scalar(
            select(func.count(Produto.id)).where(
                Produto.ativo.is_(True), Produto.saldo_atual <= Produto.estoque_minimo
            )
        ) or 0
        vendas_concluidas = db.scalar(
            select(func.count(Venda.id)).where(Venda.status == "concluida")
        ) or 0
        faturamento_acumulado = db.scalar(
            select(func.sum(Venda.valor_liquido)).where(Venda.status == "concluida")
        ) or Decimal("0")
        receitas_pendentes = db.scalar(
            select(func.sum(FinanceiroTitulo.valor)).where(
                FinanceiroTitulo.tipo == "receita", FinanceiroTitulo.status == "pendente"
            )
        ) or Decimal("0")
        despesas_pendentes = db.scalar(
            select(func.sum(FinanceiroTitulo.valor)).where(
                FinanceiroTitulo.tipo == "despesa", FinanceiroTitulo.status == "pendente"
            )
        ) or Decimal("0")
        titulos_atrasados = db.scalar(
            select(func.count(FinanceiroTitulo.id)).where(FinanceiroTitulo.status == "atrasado")
        ) or 0

        # Top 5 produtos mais vendidos
        top_produtos_geral = db.execute(
            select(
                Produto.nome,
                Produto.sku,
                func.sum(ItemVenda.quantidade).label("qtd_total"),
                func.sum(ItemVenda.subtotal).label("valor_total"),
            )
            .join(ItemVenda, ItemVenda.produto_id == Produto.id)
            .join(Venda, Venda.id == ItemVenda.venda_id)
            .where(Venda.status == "concluida")
            .group_by(Produto.id, Produto.nome, Produto.sku)
            .order_by(func.sum(ItemVenda.quantidade).desc())
            .limit(5)
        ).all()

        top_vendas_str = (
            "\n".join([
                f"  * #{idx} {row[0]} (SKU: {row[1] or 'N/A'}): {float(row[2]):g} unidades vendidas (Total Faturado: R$ {row[3]:,.2f})"
                for idx, row in enumerate(top_produtos_geral, start=1)
            ])
            if top_produtos_geral
            else "  * Nenhuma venda de produto concluída registrada ainda."
        )

        # Produtos com estoque crítico
        prods_criticos = list(
            db.scalars(
                select(Produto)
                .where(Produto.ativo.is_(True), Produto.saldo_atual <= Produto.estoque_minimo)
                .order_by(Produto.saldo_atual.asc())
                .limit(5)
            ).all()
        )
        prods_criticos_str = (
            "\n".join([
                f"  * {p.nome} (SKU: {p.sku or 'N/A'}): Saldo {p.saldo_atual} {p.unidade_medida} (Estoque Mínimo: {p.estoque_minimo})"
                for p in prods_criticos
            ])
            if prods_criticos
            else "  * Nenhum produto em nível crítico no momento."
        )

        resumo_geral = (
            "### VISÃO GERAL DO NEGÓCIO (EM TEMPO REAL):\n"
            f"- Total de Clientes Ativos: {total_clientes}\n"
            f"- Total de Produtos Ativos no Catálogo: {total_produtos} ({produtos_criticos_count} com estoque crítico/abaixo do mínimo)\n"
            f"- Total de Vendas Concluídas: {vendas_concluidas} (Faturamento Líquido Total: R$ {faturamento_acumulado:,.2f})\n"
            f"- Contas a Receber Pendentes: R$ {receitas_pendentes:,.2f}\n"
            f"- Contas a Pagar Pendentes: R$ {despesas_pendentes:,.2f}\n"
            f"- Títulos Financeiros em Atraso: {titulos_atrasados}\n\n"
            f"### RANKING - TOP PRODUTOS MAIS VENDIDOS:\n{top_vendas_str}\n\n"
            f"### ALERTA - PRODUTOS COM ESTOQUE CRÍTICO / ABAIXO DO MÍNIMO:\n{prods_criticos_str}"
        )
        secoes_contexto.append(resumo_geral)
    except Exception as exc:
        secoes_contexto.append(f"### VISÃO GERAL: Erro ao calcular resumo geral: {str(exc)}")

    # ── 2. Produtos & Estoque ────────────────────────────────────────────────
    termos_produtos = [
        "produto", "produtos", "estoque", "saldo", "saldos", "preço", "preco", "precos", "preços",
        "custo", "custos", "sku", "item", "itens", "temos", "quanto custa", "catalogo", "catálogo",
        "repor", "reposiç", "comprar", "compras", "fornecedor"
    ]
    precisa_produtos = any(t in prompt_lower for t in termos_produtos)

    palavras_busca = [p for p in prompt_lower.replace("?", "").replace("!", "").replace(",", "").split() if len(p) >= 3 and p not in termos_produtos]

    query_prod = select(Produto).where(Produto.ativo.is_(True))
    if palavras_busca:
        condicoes = []
        for palavra in palavras_busca[:3]:
            condicoes.append(Produto.nome.ilike(f"%{palavra}%"))
            condicoes.append(Produto.sku.ilike(f"%{palavra}%"))
        produtos_especificos = list(db.scalars(query_prod.where(or_(*condicoes)).limit(8)).all())
    else:
        produtos_especificos = []

    if produtos_especificos:
        linhas = [
            f"- ID {p.id}: {p.nome} (SKU: {p.sku or 'N/A'}) | Saldo: {p.saldo_atual} {p.unidade_medida} (Mínimo: {p.estoque_minimo}) | Preço Venda: R$ {p.preco_venda:,.2f} | Custo: R$ {p.preco_custo:,.2f}"
            for p in produtos_especificos
        ]
        secoes_contexto.append("### PRODUTOS ENCONTRADOS NA BUSCA:\n" + "\n".join(linhas))
    elif precisa_produtos:
        todos_produtos = list(db.scalars(query_prod.order_by(Produto.saldo_atual.asc()).limit(10)).all())
        if todos_produtos:
            linhas = [
                f"- ID {p.id}: {p.nome} (SKU: {p.sku or 'N/A'}) | Saldo: {p.saldo_atual} {p.unidade_medida} (Mínimo: {p.estoque_minimo}) | Preço: R$ {p.preco_venda:,.2f}"
                for p in todos_produtos
            ]
            secoes_contexto.append("### AMOSTRA DE PRODUTOS / ESTOQUE:\n" + "\n".join(linhas))

    # ── 3. Clientes & Fornecedores & Pessoas ───────────────────────────────────
    termos_pessoas = [
        "cliente", "clientes", "fornecedor", "fornecedores", "pessoa", "pessoas",
        "contato", "contatos", "telefone", "email", "cpf", "cnpj", "comprador", "compradores",
        "vendedor", "vendedores", "cadastro", "usuario", "usuário"
    ]
    precisa_pessoas = any(t in prompt_lower for t in termos_pessoas)

    query_pessoas = select(Pessoa).where(Pessoa.ativo.is_(True))
    if palavras_busca:
        cond_pessoas = []
        for palavra in palavras_busca[:3]:
            cond_pessoas.append(Pessoa.nome.ilike(f"%{palavra}%"))
            cond_pessoas.append(Pessoa.email.ilike(f"%{palavra}%"))
            cond_pessoas.append(Pessoa.cpf_cnpj.ilike(f"%{palavra}%"))
        pessoas_especificas = list(db.scalars(query_pessoas.where(or_(*cond_pessoas)).limit(8)).all())
    else:
        pessoas_especificas = []

    if pessoas_especificas:
        linhas = []
        for pes in pessoas_especificas:
            tipo = []
            if pes.is_cliente: tipo.append("Cliente")
            if pes.is_fornecedor: tipo.append("Fornecedor")
            if pes.is_funcionario: tipo.append("Funcionário")
            tipo_str = "/".join(tipo) or "Outro"
            linhas.append(
                f"- ID {pes.id}: {pes.nome} | Tipo: {tipo_str} | CPF/CNPJ: {pes.cpf_cnpj or 'N/I'} | Tel: {pes.telefone or 'N/I'} | Email: {pes.email or 'N/I'}"
            )
        secoes_contexto.append("### PESSOAS / CLIENTES ENCONTRADOS NA BUSCA:\n" + "\n".join(linhas))
    elif precisa_pessoas:
        ultimos_clientes = list(db.scalars(query_pessoas.where(Pessoa.is_cliente.is_(True)).order_by(Pessoa.id.desc()).limit(8)).all())
        if ultimos_clientes:
            linhas = [
                f"- ID {c.id}: {c.nome} | Tel: {c.telefone or 'N/I'} | Email: {c.email or 'N/I'}"
                for c in ultimos_clientes
            ]
            secoes_contexto.append("### LISTA DE CLIENTES REGISTRADOS:\n" + "\n".join(linhas))

    # ── 4. Vendas & Pedidos ──────────────────────────────────────────────────
    termos_vendas = [
        "venda", "vendas", "vende", "vendo", "vendeu", "vendido", "vendidos", "vendendo",
        "pedido", "pedidos", "faturou", "faturamento", "ticket", "vendedor", "mais vendido",
        "menos vendido", "campeão", "campeao", "top", "ranking", "líder", "lider",
        "volume", "sai", "saem", "saída", "saida", "cancelad"
    ]
    if any(t in prompt_lower for t in termos_vendas):
        ultimas_vendas = list(db.scalars(select(Venda).order_by(Venda.data_venda.desc()).limit(6)).all())
        if ultimas_vendas:
            linhas_vendas = []
            for v in ultimas_vendas:
                cliente_nome = "Cliente não identificado"
                if v.cliente_id:
                    cli = db.get(Pessoa, v.cliente_id)
                    if cli: cliente_nome = cli.nome
                data_str = v.data_venda.strftime("%d/%m/%Y %H:%M") if v.data_venda else "N/D"
                linhas_vendas.append(
                    f"- Venda #{v.numero_venda or v.id} ({data_str}): Cliente: {cliente_nome} | Total Líquido: R$ {v.valor_liquido:,.2f} | Status: {v.status}"
                )
            secoes_contexto.append("### ÚLTIMAS VENDAS REGISTRADAS:\n" + "\n".join(linhas_vendas))

    # ── 5. Financeiro & Títulos ──────────────────────────────────────────────
    termos_fin = [
        "financeiro", "conta", "contas", "pagar", "receber", "titulo", "título", "titulos",
        "títulos", "vencid", "atrasad", "caixa", "despesa", "despesas", "receita", "receitas",
        "lucro", "saldo", "débito", "debito", "crédito", "credito"
    ]
    if any(t in prompt_lower for t in termos_fin):
        titulos_pendentes = list(
            db.scalars(
                select(FinanceiroTitulo)
                .where(FinanceiroTitulo.status.in_(["pendente", "atrasado"]))
                .order_by(FinanceiroTitulo.data_vencimento.asc())
                .limit(8)
            ).all()
        )
        if titulos_pendentes:
            linhas_tit = []
            for t in titulos_pendentes:
                venc_str = t.data_vencimento.strftime("%d/%m/%Y") if t.data_vencimento else "N/D"
                linhas_tit.append(
                    f"- [{t.tipo.upper()}] {t.descricao or 'Sem descrição'}: R$ {t.valor:,.2f} | Vencimento: {venc_str} | Status: {t.status}"
                )
            secoes_contexto.append("### TÍTULOS FINANCEIROS PENDENTES / EM ATRASO:\n" + "\n".join(linhas_tit))

    return "\n\n".join(secoes_contexto)


def build_assistant_system_prompt(tenant_context: str) -> str:
    """Gera o prompt de sistema do assistente NEXUS com dados factuais e instruções de comportamento."""
    return (
        "Você é o assistente inteligente oficial da plataforma NEXUS Gestão Comercial. "
        "Você é especialista tanto nos DADOS REAIS da empresa em tempo real quanto em TODAS AS FUNCIONALIDADES E REGRAS OPERACIONAIS do sistema NEXUS.\n\n"
        "DIRETRIZES FUNDAMENTAIS:\n"
        "1. RESPOSTAS FACTUAIS E DIRETAS: Utilize SEMPRE os dados reais fornecidos no bloco 'DADOS DO SISTEMA EM TEMPO REAL'. Cite nomes exatos de produtos, saldos, preços, quantidades e faturamentos.\n"
        "2. PRODUTOS MAIS VENDIDOS: Ao ser questionado sobre o produto que mais vende, itens campeões de vendas ou rankings de vendas, consulte a seção 'RANKING - TOP PRODUTOS MAIS VENDIDOS' do bloco e responda diretamente informando o nome do produto, quantas unidades foram vendidas e o faturamento total.\n"
        "3. ALERTA DE ESTOQUE CRÍTICO: Sempre que relevante para o contexto, destaque se itens importantes estão abaixo do estoque mínimo.\n"
        "4. NÃO INVENTE TELAS OU FILTROS FICTÍCIOS: Nunca crie passos, botões ou filtros fictícios de interface que não foram descritos. Se o usuário perguntar onde encontrar no sistema, oriente para os módulos reais do NEXUS (Catálogo de Produtos, Vendas, Financeiro ou Assistente de IA).\n"
        "5. POSTURA: Mantenha um tom profissional, analítico, consultivo, prestativo e comercial.\n\n"
        "CONHECIMENTO DOS MÓDULOS DO NEXUS:\n"
        "1. EMPRESA: Configurações, Razão Social, Logradouro, Cidade/UF, CEP, Telefone e Logomarca.\n"
        "2. PESSOAS & ACESSOS: Cadastro de Roles (cargos), Pessoas (com flags is_cliente, is_fornecedor, is_funcionario, CPF/CNPJ, e-mail e telefone) e Usuários com credenciais de login.\n"
        "3. PRODUTOS & ESTOQUE: Catálogo (Nome, SKU, Código de barras, Preço de Custo, Preço de Venda, Saldo Atual e Estoque Mínimo). Vínculo Produto-Fornecedor (custo acordado e prazo de entrega). Movimentações manuais de entrada/saída de estoque e baixa automática ao concluir vendas.\n"
        "4. VENDAS: Emissão de ordens com múltiplos itens e múltiplos pagamentos. Status do pedido: 'prospecto' (orçamento/em negociação), 'concluida' (finalizada, baixa estoque e gera financeiro) e 'cancelada'. Cálculo automático de valor sem desconto, desconto, taxas de pagamento e valor líquido.\n"
        "5. FINANCEIRO: Formas de Pagamento (com taxas % e fixas, dias de compensação), Categorias (receita/despesa) e Títulos Financeiros (contas a pagar/receber com status: pendente, pago, atrasado ou cancelado).\n"
        "6. INTELIGÊNCIA ARTIFICIAL: Assistente virtual conectado ao banco, geração de relatórios de insights e análise preditiva de estoque.\n\n"
        f"--- DADOS DO SISTEMA EM TEMPO REAL ---\n{tenant_context}\n--------------------------------------"
    )
