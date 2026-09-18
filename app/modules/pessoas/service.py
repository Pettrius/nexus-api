from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.modules.pessoas.models import Pessoa, Role, Usuario
from app.modules.pessoas.schemas import (
    PessoaCreate, PessoaUpdate,
    RoleCreate, RoleUpdate,
    UsuarioCreate, UsuarioUpdate,
)


# ── Role ─────────────────────────────────────────────────────────────────────

def list_roles(db: Session) -> list[Role]:
    return list(db.scalars(select(Role)).all())


def get_role(db: Session, role_id: int) -> Role | None:
    return db.get(Role, role_id)


def create_role(db: Session, data: RoleCreate) -> Role:
    role = Role(**data.model_dump())
    db.add(role)
    db.commit()
    db.refresh(role)
    return role


def update_role(db: Session, role: Role, data: RoleUpdate) -> Role:
    for campo, valor in data.model_dump(exclude_unset=True).items():
        setattr(role, campo, valor)
    db.commit()
    db.refresh(role)
    return role


def delete_role(db: Session, role: Role) -> None:
    db.delete(role)
    db.commit()


# ── Pessoa ───────────────────────────────────────────────────────────────────

def list_pessoas(db: Session, skip: int = 0, limit: int = 50) -> list[Pessoa]:
    return list(db.scalars(select(Pessoa).order_by(Pessoa.nome.asc()).offset(skip).limit(limit)).all())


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
    for campo, valor in updates.items():
        setattr(pessoa, campo, valor)
    db.commit()
    db.refresh(pessoa)
    return pessoa


def delete_pessoa(db: Session, pessoa: Pessoa) -> None:
    usuario_vinculado = db.scalar(select(Usuario).where(Usuario.pessoa_id == pessoa.id))
    if usuario_vinculado:
        db.delete(usuario_vinculado)
    db.delete(pessoa)
    db.commit()


# ── Usuario ──────────────────────────────────────────────────────────────────

def list_usuarios(db: Session, skip: int = 0, limit: int = 50) -> list[Usuario]:
    return list(db.scalars(select(Usuario).offset(skip).limit(limit)).all())


def get_usuario(db: Session, usuario_id: int) -> Usuario | None:
    return db.get(Usuario, usuario_id)


def create_usuario(db: Session, data: UsuarioCreate) -> Usuario:
    usuario = Usuario(
        pessoa_id=data.pessoa_id,
        email=data.email,
        senha_hash=hash_password(data.senha),
    )
    db.add(usuario)
    db.commit()
    db.refresh(usuario)
    return usuario


def update_usuario(db: Session, usuario: Usuario, data: UsuarioUpdate) -> Usuario:
    updates = data.model_dump(exclude_unset=True)
    if "senha" in updates:
        usuario.senha_hash = hash_password(updates.pop("senha"))
    for campo, valor in updates.items():
        setattr(usuario, campo, valor)
    db.commit()
    db.refresh(usuario)
    return usuario


def delete_usuario(db: Session, usuario: Usuario) -> None:
    db.delete(usuario)
    db.commit()
