"""Baseline: o schema como ele já está em produção.

Bancos existentes não rodam esta revisão — eles foram marcados com
`alembic stamp head`. Ela serve para criar um banco novo do zero.

Revision ID: 25ec56c1b5c5
Revises:
Create Date: 2026-09-20 16:58:01.653977

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = '25ec56c1b5c5'
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('ai_configuracoes',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('provedor_padrao', sa.String(length=50), nullable=False),
    sa.Column('gemini_api_key_cifrada', sa.Text(), nullable=True),
    sa.Column('gemini_modelo', sa.String(length=100), nullable=False),
    sa.Column('ollama_modelo', sa.String(length=100), nullable=False),
    sa.Column('ollama_base_url', sa.String(length=255), nullable=True),
    sa.Column('criado_em', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
    sa.Column('atualizado_em', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('categorias_financeiras',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('nome', sa.String(length=100), nullable=False),
    sa.Column('tipo', sa.Enum('receita', 'despesa', name='tipo_categoria'), nullable=False),
    sa.Column('descricao', sa.Text(), nullable=True),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('empresa',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('nome', sa.String(length=150), nullable=False),
    sa.Column('razao_social', sa.String(length=150), nullable=True),
    sa.Column('cnpj', sa.String(length=14), nullable=True),
    sa.Column('telefone', sa.String(length=20), nullable=True),
    sa.Column('email', sa.String(length=100), nullable=True),
    sa.Column('cep', sa.String(length=10), nullable=True),
    sa.Column('logradouro', sa.String(length=200), nullable=True),
    sa.Column('numero', sa.String(length=20), nullable=True),
    sa.Column('complemento', sa.String(length=100), nullable=True),
    sa.Column('bairro', sa.String(length=100), nullable=True),
    sa.Column('cidade', sa.String(length=100), nullable=True),
    sa.Column('estado', sa.String(length=2), nullable=True),
    sa.Column('logo_url', sa.String(length=255), nullable=True),
    sa.Column('data_cadastro', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('formas_pagamento',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('nome', sa.String(length=50), nullable=False),
    sa.Column('taxa_percentual', sa.Numeric(precision=5, scale=2), nullable=False),
    sa.Column('taxa_fixa', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('dias_recebimento', sa.Integer(), nullable=False),
    sa.Column('numero_parcelas', sa.Integer(), nullable=False),
    sa.Column('intervalo_dias', sa.Integer(), nullable=False),
    sa.Column('ativo', sa.Boolean(), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('roles',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('nome', sa.String(length=50), nullable=False),
    sa.Column('descricao', sa.Text(), nullable=True),
    sa.Column('is_admin', sa.Boolean(), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('pessoas',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('nome', sa.String(length=150), nullable=False),
    sa.Column('cpf_cnpj', sa.String(length=18), nullable=True),
    sa.Column('email', sa.String(length=100), nullable=True),
    sa.Column('telefone', sa.String(length=20), nullable=True),
    sa.Column('cep', sa.String(length=9), nullable=True),
    sa.Column('logradouro', sa.String(length=200), nullable=True),
    sa.Column('numero', sa.String(length=20), nullable=True),
    sa.Column('complemento', sa.String(length=100), nullable=True),
    sa.Column('bairro', sa.String(length=100), nullable=True),
    sa.Column('cidade', sa.String(length=100), nullable=True),
    sa.Column('uf', sa.String(length=2), nullable=True),
    sa.Column('is_cliente', sa.Boolean(), nullable=False),
    sa.Column('is_fornecedor', sa.Boolean(), nullable=False),
    sa.Column('is_funcionario', sa.Boolean(), nullable=False),
    sa.Column('role_id', sa.Integer(), nullable=True),
    sa.Column('ativo', sa.Boolean(), nullable=False),
    sa.Column('data_cadastro', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['role_id'], ['roles.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('cpf_cnpj')
    )
    op.create_index(op.f('ix_pessoas_role_id'), 'pessoas', ['role_id'], unique=False)
    op.create_table('role_permissoes',
    sa.Column('role_id', sa.Integer(), nullable=False),
    sa.Column('permissao', sa.String(length=60), nullable=False),
    sa.ForeignKeyConstraint(['role_id'], ['roles.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('role_id', 'permissao')
    )
    op.create_table('produtos',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('nome', sa.String(length=150), nullable=False),
    sa.Column('descricao', sa.Text(), nullable=True),
    sa.Column('codigo_barras', sa.String(length=50), nullable=True),
    sa.Column('sku', sa.String(length=50), nullable=True),
    sa.Column('unidade_medida', sa.String(length=10), nullable=False),
    sa.Column('preco_custo', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('preco_venda', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('saldo_atual', sa.Numeric(precision=10, scale=3), nullable=False),
    sa.Column('estoque_minimo', sa.Numeric(precision=10, scale=3), nullable=False),
    sa.Column('fornecedor_id', sa.Integer(), nullable=True),
    sa.Column('ativo', sa.Boolean(), nullable=False),
    sa.Column('data_cadastro', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['fornecedor_id'], ['pessoas.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('codigo_barras'),
    sa.UniqueConstraint('sku')
    )
    op.create_index(op.f('ix_produtos_fornecedor_id'), 'produtos', ['fornecedor_id'], unique=False)
    op.create_table('usuarios',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('pessoa_id', sa.Integer(), nullable=False),
    sa.Column('email', sa.String(length=150), nullable=False),
    sa.Column('senha_hash', sa.String(length=255), nullable=False),
    sa.Column('ativo', sa.Boolean(), nullable=False),
    sa.Column('deve_trocar_senha', sa.Boolean(), nullable=False),
    sa.Column('ultimo_login', sa.DateTime(), nullable=True),
    sa.Column('data_cadastro', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['pessoa_id'], ['pessoas.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('email'),
    sa.UniqueConstraint('pessoa_id')
    )
    op.create_table('vendas',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('numero_venda', sa.Integer(), nullable=True),
    sa.Column('cliente_id', sa.Integer(), nullable=True),
    sa.Column('vendedor_id', sa.Integer(), nullable=True),
    sa.Column('valor_sem_desconto', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('desconto_tipo', sa.Enum('percentual', 'valor', name='tipo_desconto_venda'), nullable=False),
    sa.Column('desconto_valor', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('percentual_desconto', sa.Numeric(precision=5, scale=2), nullable=False),
    sa.Column('valor_com_desconto', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('valor_taxa_pagamento', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('valor_liquido', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('status', sa.Enum('prospecto', 'concluida', 'cancelada', name='status_venda'), nullable=False),
    sa.Column('observacoes', sa.Text(), nullable=True),
    sa.Column('data_venda', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['cliente_id'], ['pessoas.id'], ),
    sa.ForeignKeyConstraint(['vendedor_id'], ['pessoas.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('numero_venda')
    )
    op.create_index(op.f('ix_vendas_cliente_id'), 'vendas', ['cliente_id'], unique=False)
    op.create_index(op.f('ix_vendas_data_venda'), 'vendas', ['data_venda'], unique=False)
    op.create_index(op.f('ix_vendas_status'), 'vendas', ['status'], unique=False)
    op.create_index(op.f('ix_vendas_vendedor_id'), 'vendas', ['vendedor_id'], unique=False)
    op.create_table('ai_conversas',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=False),
    sa.Column('titulo', sa.String(length=200), nullable=False),
    sa.Column('criado_em', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
    sa.Column('atualizado_em', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['usuario_id'], ['usuarios.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_ai_conversas_criado_em'), 'ai_conversas', ['criado_em'], unique=False)
    op.create_index(op.f('ix_ai_conversas_usuario_id'), 'ai_conversas', ['usuario_id'], unique=False)
    op.create_table('financeiro_titulos',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('tipo', sa.Enum('receita', 'despesa', name='tipo_titulo'), nullable=False),
    sa.Column('descricao', sa.String(length=200), nullable=True),
    sa.Column('categoria_id', sa.Integer(), nullable=True),
    sa.Column('valor', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('data_vencimento', sa.Date(), nullable=False),
    sa.Column('data_pagamento', sa.Date(), nullable=True),
    sa.Column('status', sa.Enum('pendente', 'pago', 'cancelado', name='status_titulo'), nullable=False),
    sa.Column('forma_pagamento_id', sa.Integer(), nullable=True),
    sa.Column('pessoa_id', sa.Integer(), nullable=True),
    sa.Column('venda_id', sa.Integer(), nullable=True),
    sa.Column('observacoes', sa.Text(), nullable=True),
    sa.Column('data_criacao', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['categoria_id'], ['categorias_financeiras.id'], ),
    sa.ForeignKeyConstraint(['forma_pagamento_id'], ['formas_pagamento.id'], ),
    sa.ForeignKeyConstraint(['pessoa_id'], ['pessoas.id'], ),
    sa.ForeignKeyConstraint(['venda_id'], ['vendas.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_financeiro_titulos_categoria_id'), 'financeiro_titulos', ['categoria_id'], unique=False)
    op.create_index(op.f('ix_financeiro_titulos_data_vencimento'), 'financeiro_titulos', ['data_vencimento'], unique=False)
    op.create_index(op.f('ix_financeiro_titulos_forma_pagamento_id'), 'financeiro_titulos', ['forma_pagamento_id'], unique=False)
    op.create_index(op.f('ix_financeiro_titulos_pessoa_id'), 'financeiro_titulos', ['pessoa_id'], unique=False)
    op.create_index(op.f('ix_financeiro_titulos_status'), 'financeiro_titulos', ['status'], unique=False)
    op.create_index(op.f('ix_financeiro_titulos_venda_id'), 'financeiro_titulos', ['venda_id'], unique=False)
    op.create_table('itens_venda',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('venda_id', sa.Integer(), nullable=False),
    sa.Column('produto_id', sa.Integer(), nullable=False),
    sa.Column('quantidade', sa.Numeric(precision=10, scale=3), nullable=False),
    sa.Column('preco_unitario', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('subtotal', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.ForeignKeyConstraint(['produto_id'], ['produtos.id'], ),
    sa.ForeignKeyConstraint(['venda_id'], ['vendas.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_itens_venda_produto_id'), 'itens_venda', ['produto_id'], unique=False)
    op.create_index(op.f('ix_itens_venda_venda_id'), 'itens_venda', ['venda_id'], unique=False)
    op.create_table('movimentacoes_estoque',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('produto_id', sa.Integer(), nullable=False),
    sa.Column('usuario_id', sa.Integer(), nullable=True),
    sa.Column('tipo_movimentacao', sa.Enum('entrada', 'saida', name='tipo_mov'), nullable=False),
    sa.Column('quantidade', sa.Numeric(precision=10, scale=3), nullable=False),
    sa.Column('preco_unitario', sa.Numeric(precision=10, scale=2), nullable=True),
    sa.Column('motivo', sa.String(length=100), nullable=False),
    sa.Column('referencia_tipo', sa.String(length=50), nullable=True),
    sa.Column('referencia_id', sa.Integer(), nullable=True),
    sa.Column('data_movimentacao', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['produto_id'], ['produtos.id'], ),
    sa.ForeignKeyConstraint(['usuario_id'], ['pessoas.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_movimentacoes_estoque_data_movimentacao'), 'movimentacoes_estoque', ['data_movimentacao'], unique=False)
    op.create_index(op.f('ix_movimentacoes_estoque_produto_id'), 'movimentacoes_estoque', ['produto_id'], unique=False)
    op.create_table('produto_fornecedores',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('produto_id', sa.Integer(), nullable=False),
    sa.Column('fornecedor_id', sa.Integer(), nullable=False),
    sa.Column('preco_custo', sa.Numeric(precision=10, scale=2), nullable=True),
    sa.Column('prazo_entrega', sa.Integer(), nullable=True),
    sa.Column('observacoes', sa.Text(), nullable=True),
    sa.ForeignKeyConstraint(['fornecedor_id'], ['pessoas.id'], ),
    sa.ForeignKeyConstraint(['produto_id'], ['produtos.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('produto_id', 'fornecedor_id')
    )
    op.create_index(op.f('ix_produto_fornecedores_fornecedor_id'), 'produto_fornecedores', ['fornecedor_id'], unique=False)
    op.create_index(op.f('ix_produto_fornecedores_produto_id'), 'produto_fornecedores', ['produto_id'], unique=False)
    op.create_table('vendas_pagamentos',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('venda_id', sa.Integer(), nullable=False),
    sa.Column('forma_pagamento_id', sa.Integer(), nullable=False),
    sa.Column('valor', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('valor_taxa', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('valor_liquido', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.ForeignKeyConstraint(['forma_pagamento_id'], ['formas_pagamento.id'], ),
    sa.ForeignKeyConstraint(['venda_id'], ['vendas.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_vendas_pagamentos_forma_pagamento_id'), 'vendas_pagamentos', ['forma_pagamento_id'], unique=False)
    op.create_index(op.f('ix_vendas_pagamentos_venda_id'), 'vendas_pagamentos', ['venda_id'], unique=False)
    op.create_table('ai_mensagens',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('conversa_id', sa.Integer(), nullable=False),
    sa.Column('role', sa.Enum('user', 'assistant', 'system', name='role_mensagem_ai'), nullable=False),
    sa.Column('conteudo', sa.Text(), nullable=False),
    sa.Column('modelo', sa.String(length=100), nullable=True),
    sa.Column('criado_em', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['conversa_id'], ['ai_conversas.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_ai_mensagens_conversa_id'), 'ai_mensagens', ['conversa_id'], unique=False)
    op.create_index(op.f('ix_ai_mensagens_criado_em'), 'ai_mensagens', ['criado_em'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_ai_mensagens_criado_em'), table_name='ai_mensagens')
    op.drop_index(op.f('ix_ai_mensagens_conversa_id'), table_name='ai_mensagens')
    op.drop_table('ai_mensagens')
    op.drop_index(op.f('ix_vendas_pagamentos_venda_id'), table_name='vendas_pagamentos')
    op.drop_index(op.f('ix_vendas_pagamentos_forma_pagamento_id'), table_name='vendas_pagamentos')
    op.drop_table('vendas_pagamentos')
    op.drop_index(op.f('ix_produto_fornecedores_produto_id'), table_name='produto_fornecedores')
    op.drop_index(op.f('ix_produto_fornecedores_fornecedor_id'), table_name='produto_fornecedores')
    op.drop_table('produto_fornecedores')
    op.drop_index(op.f('ix_movimentacoes_estoque_produto_id'), table_name='movimentacoes_estoque')
    op.drop_index(op.f('ix_movimentacoes_estoque_data_movimentacao'), table_name='movimentacoes_estoque')
    op.drop_table('movimentacoes_estoque')
    op.drop_index(op.f('ix_itens_venda_venda_id'), table_name='itens_venda')
    op.drop_index(op.f('ix_itens_venda_produto_id'), table_name='itens_venda')
    op.drop_table('itens_venda')
    op.drop_index(op.f('ix_financeiro_titulos_venda_id'), table_name='financeiro_titulos')
    op.drop_index(op.f('ix_financeiro_titulos_status'), table_name='financeiro_titulos')
    op.drop_index(op.f('ix_financeiro_titulos_pessoa_id'), table_name='financeiro_titulos')
    op.drop_index(op.f('ix_financeiro_titulos_forma_pagamento_id'), table_name='financeiro_titulos')
    op.drop_index(op.f('ix_financeiro_titulos_data_vencimento'), table_name='financeiro_titulos')
    op.drop_index(op.f('ix_financeiro_titulos_categoria_id'), table_name='financeiro_titulos')
    op.drop_table('financeiro_titulos')
    op.drop_index(op.f('ix_ai_conversas_usuario_id'), table_name='ai_conversas')
    op.drop_index(op.f('ix_ai_conversas_criado_em'), table_name='ai_conversas')
    op.drop_table('ai_conversas')
    op.drop_index(op.f('ix_vendas_vendedor_id'), table_name='vendas')
    op.drop_index(op.f('ix_vendas_status'), table_name='vendas')
    op.drop_index(op.f('ix_vendas_data_venda'), table_name='vendas')
    op.drop_index(op.f('ix_vendas_cliente_id'), table_name='vendas')
    op.drop_table('vendas')
    op.drop_table('usuarios')
    op.drop_index(op.f('ix_produtos_fornecedor_id'), table_name='produtos')
    op.drop_table('produtos')
    op.drop_table('role_permissoes')
    op.drop_index(op.f('ix_pessoas_role_id'), table_name='pessoas')
    op.drop_table('pessoas')
    op.drop_table('roles')
    op.drop_table('formas_pagamento')
    op.drop_table('empresa')
    op.drop_table('categorias_financeiras')
    op.drop_table('ai_configuracoes')
