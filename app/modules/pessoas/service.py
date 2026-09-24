from fastapi import HTTPException, status
from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.orm import Session

from app.core import authz
from app.core.permissions import permissao_valida
from app.core.security import hash_password
from app.core.validators import limpar_numeros
from app.core.vinculos import impedir_exclusao_se_vinculado
from app.modules.financeiros.models import FinanceiroTitulo
from app.modules.pessoas.models import Pessoa, Role, RolePermissao, Usuario
from app.modules.pessoas.schemas import (
    PessoaCreate,
    PessoaUpdate,
    RoleCreate,
    RoleRead,
    RoleUpdate,
    UsuarioCreate,
    UsuarioUpdate,
)
from app.modules.produtos.models import MovimentacaoEstoque, Produto, ProdutoFornecedor
from app.modules.vendas.models import Venda

# ── Role ─────────────────────────────────────────────────────────────────────

def _validar_permissoes(permissoes: list[str]) -> list[str]:
    """Rejeita chaves que não existem no catálogo (app.core.permissions)."""
    limpas = sorted({p.strip() for p in permissoes if p and p.strip()})
    desconhecidas = [p for p in limpas if not permissao_valida(p)]
    if desconhecidas:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Permissões desconhecidas: {', '.join(desconhecidas)}.",
        )
    return limpas


def _contagem_funcionarios_por_role(db: Session) -> dict[int, int]:
    linhas = db.execute(
        select(Pessoa.role_id, func.count(Pessoa.id))
        .where(Pessoa.role_id.is_not(None))
        .group_by(Pessoa.role_id)
    ).all()
    return {role_id: total for role_id, total in linhas}


def _montar_role_read(role: Role, total_funcionarios: int = 0) -> RoleRead:
    return RoleRead(
        id=role.id,
        nome=role.nome,
        descricao=role.descricao,
        is_admin=role.is_admin,
        permissoes=sorted(rp.permissao for rp in role.permissoes),
        total_funcionarios=total_funcionarios,
    )


def list_roles(db: Session) -> list[RoleRead]:
    roles = list(db.scalars(select(Role).order_by(Role.nome.asc())).all())
    contagens = _contagem_funcionarios_por_role(db)
    return [_montar_role_read(r, contagens.get(r.id, 0)) for r in roles]


def get_role(db: Session, role_id: int) -> Role | None:
    return db.get(Role, role_id)


def role_read(db: Session, role: Role) -> RoleRead:
    total = db.scalar(select(func.count(Pessoa.id)).where(Pessoa.role_id == role.id)) or 0
    return _montar_role_read(role, total)


def role_is_admin(db: Session, role_id: int | None) -> bool:
    if role_id is None:
        return False
    role = db.get(Role, role_id)
    return bool(role and role.is_admin)


def _garantir_role_editavel(role: Role) -> None:
    if role.is_admin:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="O papel Administrador possui acesso total e não pode ser alterado ou removido.",
        )


def create_role(db: Session, data: RoleCreate) -> RoleRead:
    permissoes = _validar_permissoes(data.permissoes)
    role = Role(nome=data.nome, descricao=data.descricao, is_admin=False)
    role.permissoes = [RolePermissao(permissao=p) for p in permissoes]
    db.add(role)
    db.commit()
    db.refresh(role)
    authz.invalidar_por_sessao(db)
    return role_read(db, role)


def update_role(db: Session, role: Role, data: RoleUpdate) -> RoleRead:
    _garantir_role_editavel(role)
    for campo, valor in data.model_dump(exclude_unset=True).items():
        setattr(role, campo, valor)
    db.commit()
    db.refresh(role)
    authz.invalidar_por_sessao(db)
    return role_read(db, role)


def set_role_permissoes(db: Session, role: Role, permissoes: list[str]) -> RoleRead:
    """Substitui por completo o conjunto de permissões de um papel."""
    _garantir_role_editavel(role)
    desejadas = set(_validar_permissoes(permissoes))
    atuais = {rp.permissao for rp in role.permissoes}

    for rp in list(role.permissoes):
        if rp.permissao not in desejadas:
            role.permissoes.remove(rp)
    for nova in sorted(desejadas - atuais):
        role.permissoes.append(RolePermissao(permissao=nova))

    db.commit()
    db.refresh(role)
    authz.invalidar_por_sessao(db)
    return role_read(db, role)


def delete_role(db: Session, role: Role) -> None:
    _garantir_role_editavel(role)
    em_uso = db.scalar(select(func.count(Pessoa.id)).where(Pessoa.role_id == role.id)) or 0
    if em_uso:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Este papel está atribuído a {em_uso} pessoa(s). "
                "Altere o papel dessas pessoas antes de excluí-lo."
            ),
        )
    db.delete(role)
    db.commit()
    authz.invalidar_por_sessao(db)


# ── Pessoa ───────────────────────────────────────────────────────────────────

def _contar_admins_ativos(db: Session, ignorar_pessoa_id: int | None = None) -> int:
    """Quantos funcionários ativos, com login ativo, ainda têm papel de administrador."""
    stmt = (
        select(func.count(Usuario.id))
        .join(Pessoa, Pessoa.id == Usuario.pessoa_id)
        .join(Role, Role.id == Pessoa.role_id)
        .where(
            Usuario.ativo.is_(True),
            Pessoa.ativo.is_(True),
            Role.is_admin.is_(True),
        )
    )
    if ignorar_pessoa_id is not None:
        stmt = stmt.where(Pessoa.id != ignorar_pessoa_id)
    return db.scalar(stmt) or 0


def _garantir_nao_e_ultimo_admin(db: Session, pessoa: Pessoa, acao: str) -> None:
    """Impede que a empresa fique sem nenhum administrador com acesso."""
    if not role_is_admin(db, pessoa.role_id):
        return
    if _contar_admins_ativos(db, ignorar_pessoa_id=pessoa.id) == 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Não é possível {acao}: esta é a única pessoa com acesso de administrador. "
                "Promova outro funcionário a administrador antes de continuar."
            ),
        )


def query_pessoas(busca: str | None = None, tipo: str | None = None) -> Select:
    """Consulta das pessoas, já filtrada — quem pagina é o chamador."""
    consulta = select(Pessoa).order_by(Pessoa.nome.asc())

    if tipo == "cliente":
        # Contato sem marcação nenhuma também compra: é o balcão de sempre.
        consulta = consulta.where(
            or_(
                Pessoa.is_cliente.is_(True),
                and_(Pessoa.is_fornecedor.is_(False), Pessoa.is_funcionario.is_(False)),
            )
        )
    elif tipo == "fornecedor":
        consulta = consulta.where(Pessoa.is_fornecedor.is_(True))
    elif tipo == "colaborador":
        consulta = consulta.where(Pessoa.is_funcionario.is_(True))

    if busca and busca.strip():
        termo = f"%{busca.strip()}%"
        condicoes = [
            Pessoa.nome.ilike(termo),
            Pessoa.email.ilike(termo),
            Pessoa.cidade.ilike(termo),
            Pessoa.bairro.ilike(termo),
        ]
        # CPF/CNPJ e telefone são gravados só com dígitos: quem digita com
        # máscara precisa achar assim mesmo.
        digitos = limpar_numeros(busca)
        if digitos:
            condicoes.append(Pessoa.cpf_cnpj.like(f"%{digitos}%"))
            condicoes.append(Pessoa.telefone.like(f"%{digitos}%"))
        consulta = consulta.where(or_(*condicoes))

    return consulta


def list_pessoas(db: Session, skip: int = 0, limit: int = 50, busca: str | None = None,
                 tipo: str | None = None) -> list[Pessoa]:
    return list(db.scalars(query_pessoas(busca, tipo).offset(skip).limit(limit)).all())


def get_pessoa(db: Session, pessoa_id: int) -> Pessoa | None:
    return db.get(Pessoa, pessoa_id)


def create_pessoa(db: Session, data: PessoaCreate) -> Pessoa:
    if data.cpf_cnpj:
        existente = db.scalar(select(Pessoa).where(Pessoa.cpf_cnpj == data.cpf_cnpj))
        if existente:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"O CPF/CNPJ informado já está cadastrado para '{existente.nome}'."
            )
    pessoa = Pessoa(**data.model_dump())
    db.add(pessoa)
    db.commit()
    db.refresh(pessoa)
    return pessoa


def update_pessoa(db: Session, pessoa: Pessoa, data: PessoaUpdate) -> Pessoa:
    updates = data.model_dump(exclude_unset=True)
    novo_cpf_cnpj = updates.get("cpf_cnpj")
    if novo_cpf_cnpj and novo_cpf_cnpj != pessoa.cpf_cnpj:
        existente = db.scalar(select(Pessoa).where(Pessoa.cpf_cnpj == novo_cpf_cnpj, Pessoa.id != pessoa.id))
        if existente:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"O CPF/CNPJ informado já está cadastrado para '{existente.nome}'."
            )

    # Tirar o papel de administrador (ou desativar) não pode deixar a empresa sem admin.
    troca_papel = "role_id" in updates and updates["role_id"] != pessoa.role_id
    perde_admin = troca_papel and not role_is_admin(db, updates["role_id"])
    e_desativada = updates.get("ativo") is False
    if perde_admin or e_desativada:
        _garantir_nao_e_ultimo_admin(
            db, pessoa, "alterar o papel" if perde_admin else "desativar esta pessoa"
        )

    for campo, valor in updates.items():
        setattr(pessoa, campo, valor)
    db.commit()
    db.refresh(pessoa)

    # O papel (ou o status) mudou: o acesso precisa refletir isso na próxima requisição.
    if troca_papel or "ativo" in updates:
        authz.invalidar_por_sessao(db)
    return pessoa


def _vinculos_da_pessoa(db: Session, pessoa_id: int) -> list[tuple[int, str, str]]:
    """Onde o histórico aponta para esta pessoa."""
    def contar(consulta) -> int:
        return db.scalar(consulta) or 0

    produtos_fornecidos = contar(
        select(func.count(func.distinct(Produto.id))).where(
            or_(
                Produto.fornecedor_id == pessoa_id,
                Produto.id.in_(select(ProdutoFornecedor.produto_id).where(ProdutoFornecedor.fornecedor_id == pessoa_id)),
            )
        )
    )
    return [
        (contar(select(func.count(Venda.id)).where(Venda.cliente_id == pessoa_id)),
         "venda como cliente", "vendas como cliente"),
        (contar(select(func.count(Venda.id)).where(Venda.vendedor_id == pessoa_id)),
         "venda como vendedor", "vendas como vendedor"),
        (contar(select(func.count(FinanceiroTitulo.id)).where(FinanceiroTitulo.pessoa_id == pessoa_id)),
         "título financeiro", "títulos financeiros"),
        (produtos_fornecidos, "produto como fornecedor", "produtos como fornecedor"),
        (contar(select(func.count(MovimentacaoEstoque.id)).where(MovimentacaoEstoque.usuario_id == pessoa_id)),
         "movimentação de estoque", "movimentações de estoque"),
    ]


def delete_pessoa(db: Session, pessoa: Pessoa) -> None:
    _garantir_nao_e_ultimo_admin(db, pessoa, "excluir esta pessoa")
    impedir_exclusao_se_vinculado(
        pessoa.nome,
        _vinculos_da_pessoa(db, pessoa.id),
        "O histórico precisa continuar apontando para este cadastro.",
    )
    usuario_vinculado = db.scalar(select(Usuario).where(Usuario.pessoa_id == pessoa.id))
    if usuario_vinculado:
        db.delete(usuario_vinculado)
    db.delete(pessoa)
    db.commit()
    authz.invalidar_por_sessao(db)


# ── Usuario ──────────────────────────────────────────────────────────────────

def list_usuarios(db: Session, skip: int = 0, limit: int = 50) -> list[Usuario]:
    return list(db.scalars(select(Usuario).offset(skip).limit(limit)).all())


def get_usuario(db: Session, usuario_id: int) -> Usuario | None:
    return db.get(Usuario, usuario_id)


def get_usuario_por_email(db: Session, email: str) -> Usuario | None:
    return db.scalar(select(Usuario).where(Usuario.email == email.strip().lower()))


def create_usuario(db: Session, data: UsuarioCreate) -> Usuario:
    """Cria o login de um funcionário. A senha é definida pelo administrador e
    o funcionário é obrigado a trocá-la no primeiro acesso."""
    pessoa = db.get(Pessoa, data.pessoa_id)
    if pessoa is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Pessoa não encontrada para vincular o acesso.",
        )
    if not pessoa.is_funcionario:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"'{pessoa.nome}' não está marcado como funcionário e não pode ter acesso ao sistema.",
        )
    if not pessoa.ativo:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"'{pessoa.nome}' está inativo. Reative o cadastro antes de criar o acesso.",
        )
    if pessoa.role_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Defina um papel de acesso para '{pessoa.nome}' antes de criar o login — "
                "sem papel o usuário entra no sistema sem nenhuma permissão."
            ),
        )

    if db.scalar(select(Usuario).where(Usuario.pessoa_id == pessoa.id)):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"'{pessoa.nome}' já possui um acesso cadastrado.",
        )
    if get_usuario_por_email(db, data.email):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Este e-mail de login já está em uso por outro usuário.",
        )

    usuario = Usuario(
        pessoa_id=pessoa.id,
        email=data.email,
        senha_hash=hash_password(data.senha),
        deve_trocar_senha=True,
    )
    db.add(usuario)
    db.commit()
    db.refresh(usuario)
    authz.invalidar_por_sessao(db)
    return usuario


def update_usuario(db: Session, usuario: Usuario, data: UsuarioUpdate) -> Usuario:
    updates = data.model_dump(exclude_unset=True)

    novo_email = updates.get("email")
    if novo_email and novo_email != usuario.email and get_usuario_por_email(db, novo_email):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Este e-mail de login já está em uso por outro usuário.",
        )

    if updates.get("ativo") is False:
        pessoa = db.get(Pessoa, usuario.pessoa_id)
        if pessoa is not None:
            _garantir_nao_e_ultimo_admin(db, pessoa, "bloquear este acesso")

    if "senha" in updates:
        # Senha trocada por um administrador: exige nova troca no próximo acesso.
        usuario.senha_hash = hash_password(updates.pop("senha"))
        usuario.deve_trocar_senha = True

    for campo, valor in updates.items():
        setattr(usuario, campo, valor)
    db.commit()
    db.refresh(usuario)
    authz.invalidar_por_sessao(db)
    return usuario


def resetar_senha(db: Session, usuario: Usuario, nova_senha: str) -> Usuario:
    usuario.senha_hash = hash_password(nova_senha)
    usuario.deve_trocar_senha = True
    db.commit()
    db.refresh(usuario)
    return usuario


def delete_usuario(db: Session, usuario: Usuario) -> None:
    pessoa = db.get(Pessoa, usuario.pessoa_id)
    if pessoa is not None:
        _garantir_nao_e_ultimo_admin(db, pessoa, "excluir este acesso")
    db.delete(usuario)
    db.commit()
    authz.invalidar_por_sessao(db)
