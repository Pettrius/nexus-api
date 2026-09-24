"""Categoria financeira marca compra de mercadoria para revenda.

Despesas nessas categorias ficam fora das despesas operacionais do resultado:
o custo do que foi vendido já entra pelo CMV. Bancos existentes começam com
todas as categorias desmarcadas — marque a de compras na tela do financeiro.

Revision ID: bf887e603cd2
Revises: 25ec56c1b5c5
Create Date: 2026-09-23 23:25:22.868852
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = 'bf887e603cd2'
down_revision: str | Sequence[str] | None = '25ec56c1b5c5'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column('categorias_financeiras', sa.Column('custo_mercadoria', sa.Boolean(), server_default=sa.text('0'), nullable=False))


def downgrade() -> None:
    op.drop_column('categorias_financeiras', 'custo_mercadoria')
