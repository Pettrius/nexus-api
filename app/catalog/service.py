import re
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.catalog.models import Tenant
from app.catalog.schemas import (
    TenantCreate,
    TenantProvisionRequest,
    TenantProvisionResponse,
    TenantRead,
)
from app.config import settings
from app.core.permissions import PAPEIS_PADRAO
from app.core.security import encrypt_db_password, hash_password
from app.core.validators import limpar_numeros
from app.database.tenant import (
    TenantBase,
    get_tenant_engine,
    get_tenant_sessionmaker,
)
from app.modules.auth import service as auth_service
from app.modules.empresa.models import Empresa
from app.modules.financeiros.models import CategoriaFinanceira, FormaPagamento
from app.modules.pessoas.models import Pessoa, Role, RolePermissao, Usuario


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


def provision_tenant(catalog_db: Session, data: TenantProvisionRequest) -> TenantProvisionResponse:
    """Provisiona uma nova empresa completa:
    1. Registra o Tenant no catálogo.
    2. Cria o banco de dados e schema de tabelas via SQLAlchemy.
    3. Inicializa sementes padrão (Empresa, Roles, Admin, Formas de Pagamento, Categorias).
    4. Retorna o Tenant criado e tokens JWT de acesso imediato.
    """
    identificador_limpo = re.sub(r"[^a-zA-Z0-9_]", "_", data.identificador.lower().strip())
    if not identificador_limpo:
        raise ValueError("Identificador da empresa inválido.")

    # 1. Verificar se já existe no catálogo
    existente = get_tenant_by_identificador(catalog_db, identificador_limpo)
    if existente:
        raise ValueError(f"O identificador '{identificador_limpo}' já está em uso por outra empresa.")

    db_name = f"nexus_tenant_{identificador_limpo}"

    # 2. Criar registro no catálogo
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
    catalog_db.commit()
    catalog_db.refresh(tenant)

    # 3. Criar Banco de Dados do Tenant caso não exista
    # Usa a conexão do catálogo ou credencial mestre para emitir CREATE DATABASE
    try:
        from app.database.catalog import engine as catalog_engine
        with catalog_engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
            conn.execute(text(f"CREATE DATABASE IF NOT EXISTS `{db_name}` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"))
    except Exception as e:
        # Se for o mesmo banco ou sem permissão de DDL global, tenta seguir
        pass

    # 4. Criar todas as tabelas no banco do tenant
    tenant_engine = get_tenant_engine(tenant)
    TenantBase.metadata.create_all(bind=tenant_engine)

    # 5. Popular dados iniciais da empresa e usuário administrador
    tenant_session = get_tenant_sessionmaker(tenant)()
    try:
        # Empresa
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

        # Pessoa & Usuário Administrador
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

        # Formas de Pagamento Padrão
        formas = [
            FormaPagamento(nome="Dinheiro", taxa_percentual=0, taxa_fixa=0, dias_recebimento=0),
            FormaPagamento(nome="PIX", taxa_percentual=0, taxa_fixa=0, dias_recebimento=0),
            FormaPagamento(nome="Cartão de Débito", taxa_percentual=1.5, taxa_fixa=0, dias_recebimento=1),
            FormaPagamento(nome="Cartão de Crédito", taxa_percentual=3.0, taxa_fixa=0, dias_recebimento=30),
            FormaPagamento(nome="Cartão de Crédito 3x", taxa_percentual=4.5, taxa_fixa=0,
                           dias_recebimento=30, numero_parcelas=3, intervalo_dias=30),
        ]
        tenant_session.add_all(formas)

        # Categorias Financeiras Padrão
        categorias = [
            CategoriaFinanceira(nome="Vendas de Mercadorias", tipo="receita", descricao="Receita de vendas de balcão"),
            CategoriaFinanceira(nome="Despesas Operacionais", tipo="despesa", descricao="Gastos diários e reposição"),
        ]
        tenant_session.add_all(categorias)

        tenant_session.commit()
        tenant_session.refresh(usuario_admin)

        # 6. Gerar tokens JWT de acesso
        token_data = auth_service.build_tokens(
            user_id=usuario_admin.id,
            tenant_id=tenant.id,
            role_id=role_admin.id,
        )

        return TenantProvisionResponse(
            tenant=TenantRead.model_validate(tenant),
            access_token=token_data.access_token,
            refresh_token=token_data.refresh_token,
            token_type=token_data.token_type,
        )
    finally:
        tenant_session.close()