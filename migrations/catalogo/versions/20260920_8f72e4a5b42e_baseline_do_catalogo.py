"""Baseline: a tabela `tenants` como ela já está em produção.

O catálogo existente foi marcado com `alembic -c alembic-catalogo.ini stamp
head`; esta revisão serve para levantar um catálogo novo do zero.

Revision ID: 8f72e4a5b42e
Revises:
Create Date: 2026-09-20 16:58:45.114467

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = '8f72e4a5b42e'
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('tenants',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('identificador', sa.String(length=50), nullable=False),
    sa.Column('nome', sa.String(length=150), nullable=False),
    sa.Column('db_host', sa.String(length=255), nullable=False),
    sa.Column('db_port', sa.Integer(), nullable=False),
    sa.Column('db_name', sa.String(length=100), nullable=False),
    sa.Column('db_user', sa.String(length=100), nullable=True),
    sa.Column('db_senha_cifrada', sa.LargeBinary(length=512), nullable=True),
    sa.Column('ativo', sa.Boolean(), nullable=False),
    sa.Column('is_platform_admin', sa.Boolean(), nullable=False),
    sa.Column('data_criacao', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
    sa.Column('data_atualizacao', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('identificador')
    )


def downgrade() -> None:
    op.drop_table('tenants')
