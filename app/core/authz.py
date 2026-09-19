"""Resolução das permissões efetivas de um usuário.

As permissões são lidas do banco do tenant a cada requisição (e não das claims do
token), para que trocar o papel de alguém — ou desativar o acesso — valha na hora,
sem esperar o token expirar. Um cache curto em memória evita pagar duas queries por
requisição; ele é invalidado explicitamente quando papéis ou vínculos mudam.
"""
import threading
import time
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import Permissao
from app.modules.pessoas.models import Pessoa, Role, RolePermissao, Usuario

CACHE_TTL_SEGUNDOS = 30

_cache: dict[tuple[int, int], tuple[float, "AcessoUsuario"]] = {}
_lock = threading.Lock()


@dataclass(frozen=True)
class AcessoUsuario:
    """Fotografia do acesso de um usuário no momento da requisição."""

    usuario_ativo: bool
    role_id: int | None
    role_nome: str | None
    is_admin: bool
    permissoes: frozenset[str]

    def pode(self, permissao: Permissao) -> bool:
        # O papel administrador passa em tudo, inclusive no que for criado depois.
        if self.is_admin:
            return True
        return permissao.value in self.permissoes

    def permissoes_efetivas(self) -> list[str]:
        """Lista enviada ao frontend para esconder menus e botões."""
        if self.is_admin:
            return sorted(p.value for p in Permissao)
        return sorted(self.permissoes)


_SEM_ACESSO = AcessoUsuario(
    usuario_ativo=False, role_id=None, role_nome=None, is_admin=False, permissoes=frozenset()
)


def _carregar_do_banco(db: Session, usuario_id: int) -> AcessoUsuario:
    linha = db.execute(
        select(Usuario.ativo, Pessoa.ativo, Pessoa.role_id, Role.nome, Role.is_admin)
        .join(Pessoa, Pessoa.id == Usuario.pessoa_id)
        .outerjoin(Role, Role.id == Pessoa.role_id)
        .where(Usuario.id == usuario_id)
    ).first()

    if linha is None:
        return _SEM_ACESSO

    usuario_ativo, pessoa_ativa, role_id, role_nome, is_admin = linha
    if not usuario_ativo or not pessoa_ativa:
        return _SEM_ACESSO

    # Funcionário sem papel não recebe nenhuma permissão (nega por padrão).
    if role_id is None:
        return AcessoUsuario(
            usuario_ativo=True, role_id=None, role_nome=None, is_admin=False, permissoes=frozenset()
        )

    if is_admin:
        permissoes: frozenset[str] = frozenset()
    else:
        permissoes = frozenset(
            db.scalars(
                select(RolePermissao.permissao).where(RolePermissao.role_id == role_id)
            ).all()
        )

    return AcessoUsuario(
        usuario_ativo=True,
        role_id=role_id,
        role_nome=role_nome,
        is_admin=bool(is_admin),
        permissoes=permissoes,
    )


def resolver_acesso(db: Session, tenant_id: int, usuario_id: int) -> AcessoUsuario:
    chave = (tenant_id, usuario_id)
    agora = time.monotonic()

    entrada = _cache.get(chave)
    if entrada is not None and entrada[0] > agora:
        return entrada[1]

    acesso = _carregar_do_banco(db, usuario_id)
    with _lock:
        _cache[chave] = (agora + CACHE_TTL_SEGUNDOS, acesso)
    return acesso


def invalidar_tenant(tenant_id: int) -> None:
    """Descarta o cache de todos os usuários de um tenant.

    Chamado após qualquer mudança que afete permissões (papel criado/editado/excluído,
    papel de funcionário alterado, acesso bloqueado), para que o efeito seja imediato.
    """
    with _lock:
        for chave in [k for k in _cache if k[0] == tenant_id]:
            _cache.pop(chave, None)


def invalidar_por_sessao(db: Session) -> None:
    """Invalida o cache do tenant dono da sessão informada.

    O tenant_id é gravado em `session.info` por `get_tenant_session`. Em scripts e
    seeds (onde a sessão é aberta na mão) não há tenant_id: nesse caso limpa tudo,
    que é seguro e irrelevante em termos de custo.
    """
    tenant_id = db.info.get("tenant_id")
    if tenant_id is None:
        invalidar_tudo()
    else:
        invalidar_tenant(tenant_id)


def invalidar_tudo() -> None:
    with _lock:
        _cache.clear()
