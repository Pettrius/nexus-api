import logging
import re

from sqlalchemy import select, text
from sqlalchemy.orm import Session

# Importa TODOS os models do tenant: o create_all do provisionamento só cria as
# tabelas já importadas, e uma FK para uma tabela ausente derruba o cadastro.
import app.database.registry  # noqa: F401
from app.catalog.models import Tenant
from app.catalog.schemas import (
    TenantCreate,
    TenantProvisionRequest,
    TenantProvisionResponse,
    TenantRead,
)
from app.core.permissions import PAPEIS_PADRAO
from app.core.security import encrypt_db_password, hash_password
from app.core.validators import limpar_numeros
from app.database.tenant import (
    TenantBase,
    descartar_conexoes,
    get_tenant_engine,
    get_tenant_sessionmaker,
)
from app.database.versionamento import marcar_tenant_como_atual
from app.modules.auth import service as auth_service
from app.modules.empresa.models import Empresa
from app.modules.financeiros.models import CategoriaFinanceira, FormaPagamento
from app.modules.pessoas.models import Pessoa, Role, RolePermissao, Usuario

logger = logging.getLogger(__name__)


def get_tenant_by_id(db: Session, tenant_id: int) -> Tenant | None:
    return db.get(Tenant, tenant_id)


def get_tenant_by_identificador(db: Session, identificador: str) -> Tenant | None:
    return db.scalar(select(Tenant).where(Tenant.identificador == identificador.lower().strip()))


def list_tenants(db: Session, skip: int = 0, limit: int = 50) -> list[Tenant]:
    return list(
        db.scalars(
            select(Tenant)
            .order_by(Tenant.data_criacao.desc())
            .offset(skip)
            .limit(limit)
        ).all()
    )


def create_tenant(db: Session, data: TenantCreate) -> Tenant:
    db_senha_cifrada = None
    if data.db_senha:
        db_senha_cifrada = encrypt_db_password(data.db_senha)

    tenant = Tenant(
        identificador=data.identificador.lower().strip(),
        nome=data.nome,
        db_host=data.db_host,
        db_port=data.db_port,
        db_name=data.db_name,
        db_user=data.db_user,
        db_senha_cifrada=db_senha_cifrada,
        ativo=True,
        is_platform_admin=False,  # concedido apenas manualmente, nunca pela API
    )
    db.add(tenant)
    db.commit()
    db.refresh(tenant)
    return tenant


def update_tenant_status(db: Session, tenant: Tenant, ativo: bool) -> Tenant:
    tenant.ativo = ativo
    db.commit()
    db.refresh(tenant)
    return tenant


def _criar_banco_do_tenant(db_name: str) -> None:
    """Cria o banco de dados da empresa.

    Nada aqui pode ser engolido: sem banco não existe empresa, e um erro
    silencioso deixava o tenant registrado no catálogo apontando para o vazio.
    """
    from app.database.catalog import engine as catalog_engine

    with catalog_engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        if conn.execute(text("SHOW DATABASES LIKE :nome"), {"nome": db_name}).first():
            raise ValueError(
                f"Já existe um banco de dados chamado '{db_name}'. "
                "Escolha outro identificador para a empresa."
            )
        # db_name vem do identificador já reduzido a [a-zA-Z0-9_]: seguro interpolar.
        conn.execute(
            text(f"CREATE DATABASE `{db_name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
        )


def _remover_banco_do_tenant(db_name: str) -> None:
    """Desfaz a criação do banco quando o provisionamento falha no meio."""
    try:
        from app.database.catalog import engine as catalog_engine

        with catalog_engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            conn.execute(text(f"DROP DATABASE IF EXISTS `{db_name}`"))
    except Exception:
        # A empresa não foi criada de qualquer forma; sobra um banco vazio para limpeza manual.
        logger.exception("Falha ao remover o banco '%s' de um provisionamento desfeito", db_name)


def _semear_banco_do_tenant(tenant: Tenant, data: TenantProvisionRequest) -> tuple[int, int]:
    """Cria as tabelas e os dados iniciais da empresa.

    Devolve (usuario_admin_id, role_admin_id) para a emissão dos tokens.
    """
    engine = get_tenant_engine(tenant)
    TenantBase.metadata.create_all(bind=engine)
    # O banco nasce no formato mais novo: marcá-lo evita que o próximo
    # `alembic upgrade` tente criar tudo de novo.
    marcar_tenant_como_atual(engine)

    tenant_session = get_tenant_sessionmaker(tenant)()
    try:
        empresa = Empresa(
            nome=data.nome_empresa,
            email=str(data.admin_email).strip().lower(),
            telefone=limpar_numeros(data.telefone) or None,  # mesmo formato do cadastro da empresa
        )
        tenant_session.add(empresa)

        # Papéis padrão, já com as permissões definidas em app.core.permissions.
        # "Administrador" nasce com is_admin=True: acesso total, sem lista fixa.
        roles_criados: dict[str, Role] = {}
        for nome_papel, descricao, is_admin, permissoes in PAPEIS_PADRAO:
            role = Role(nome=nome_papel, descricao=descricao, is_admin=is_admin)
            role.permissoes = [RolePermissao(permissao=p.value) for p in permissoes]
            tenant_session.add(role)
            roles_criados[nome_papel] = role
        tenant_session.flush()
        role_admin = roles_criados["Administrador"]

        pessoa_admin = Pessoa(
            nome=data.admin_nome,
            email=str(data.admin_email),
            telefone=data.telefone,
            is_funcionario=True,
            role_id=role_admin.id,
            ativo=True,
        )
        tenant_session.add(pessoa_admin)
        tenant_session.flush()

        usuario_admin = Usuario(
            pessoa_id=pessoa_admin.id,
            email=str(data.admin_email),
            senha_hash=hash_password(data.admin_senha),
            ativo=True,
        )
        tenant_session.add(usuario_admin)

        formas = [
            FormaPagamento(nome="Dinheiro", taxa_percentual=0, taxa_fixa=0, dias_recebimento=0),
            FormaPagamento(nome="PIX", taxa_percentual=0, taxa_fixa=0, dias_recebimento=0),
            FormaPagamento(nome="Cartão de Débito", taxa_percentual=1.5, taxa_fixa=0, dias_recebimento=1),
            FormaPagamento(nome="Cartão de Crédito", taxa_percentual=3.0, taxa_fixa=0, dias_recebimento=30),
            FormaPagamento(nome="Cartão de Crédito 3x", taxa_percentual=4.5, taxa_fixa=0,
                           dias_recebimento=30, numero_parcelas=3, intervalo_dias=30),
        ]
        tenant_session.add_all(formas)

        categorias = [
            CategoriaFinanceira(nome="Vendas de Mercadorias", tipo="receita", descricao="Receita de vendas de balcão"),
            CategoriaFinanceira(nome="Despesas Operacionais", tipo="despesa", descricao="Gastos diários e reposição"),
        ]
        tenant_session.add_all(categorias)

        tenant_session.commit()
        return usuario_admin.id, role_admin.id
    except Exception:
        tenant_session.rollback()
        raise
    finally:
        tenant_session.close()


def provision_tenant(catalog_db: Session, data: TenantProvisionRequest) -> TenantProvisionResponse:
    """Provisiona uma nova empresa completa:
    1. Registra o Tenant no catálogo.
    2. Cria o banco de dados e schema de tabelas via SQLAlchemy.
    3. Inicializa sementes padrão (Empresa, Roles, Admin, Formas de Pagamento, Categorias).
    4. Retorna o Tenant criado e tokens JWT de acesso imediato.

    Ou tudo isso acontece, ou nada fica para trás: o registro no catálogo só é
    confirmado depois que o banco da empresa está de pé e semeado.
    """
    identificador_limpo = re.sub(r"[^a-zA-Z0-9_]", "_", data.identificador.lower().strip())
    if not identificador_limpo:
        raise ValueError("Identificador da empresa inválido.")

    existente = get_tenant_by_identificador(catalog_db, identificador_limpo)
    if existente:
        raise ValueError(f"O identificador '{identificador_limpo}' já está em uso por outra empresa.")

    db_name = f"nexus_tenant_{identificador_limpo}"

    tenant = Tenant(
        identificador=identificador_limpo,
        nome=data.nome_empresa,
        db_host="localhost",
        db_port=3306,
        db_name=db_name,
        db_user=None,  # usa credencial compartilhada configurada no settings
        db_senha_cifrada=None,
        ativo=True,
        is_platform_admin=False,  # auto-cadastro nunca cria administrador da plataforma
    )
    catalog_db.add(tenant)
    catalog_db.flush()  # dá id ao tenant sem publicá-lo no catálogo

    banco_criado = False
    try:
        _criar_banco_do_tenant(db_name)
        banco_criado = True
        usuario_admin_id, role_admin_id = _semear_banco_do_tenant(tenant, data)
    except Exception:
        catalog_db.rollback()
        descartar_conexoes(tenant.id)  # o id volta a ficar livre para o próximo tenant
        if banco_criado:
            _remover_banco_do_tenant(db_name)
        raise

    catalog_db.commit()
    catalog_db.refresh(tenant)

    token_data = auth_service.build_tokens(
        user_id=usuario_admin_id,
        tenant_id=tenant.id,
        role_id=role_admin_id,
    )

    return TenantProvisionResponse(
        tenant=TenantRead.model_validate(tenant),
        access_token=token_data.access_token,
        refresh_token=token_data.refresh_token,
        token_type=token_data.token_type,
    )
