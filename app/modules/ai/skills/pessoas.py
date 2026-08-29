"""Skills do Agente de IA para pesquisa de Clientes, Fornecedores e Pessoas."""
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.modules.ai.skills.base import skill
from app.modules.pessoas.models import Pessoa, Role


@skill(
    name="buscar_pessoas",
    description="Pesquisa clientes, fornecedores e colaboradores cadastrados por nome, CPF/CNPJ, e-mail ou telefone.",
    parameters={
        "type": "object",
        "properties": {
            "termo": {
                "type": "string",
                "description": "Texto a buscar (nome, documento, e-mail ou telefone)",
            },
            "tipo": {
                "type": "string",
                "enum": ["cliente", "fornecedor", "funcionario", "todos"],
                "description": "Tipo de pessoa a filtrar (padrão: 'todos')",
            },
            "limite": {
                "type": "integer",
                "description": "Quantidade máxima de registros (padrão: 10)",
            },
        },
    },
)
def buscar_pessoas(
    db: Session,
    termo: str | None = None,
    tipo: str = "todos",
    limite: int = 10,
) -> dict:
    limite_ajustado = min(max(limite or 10, 1), 30)
    query = select(Pessoa).where(Pessoa.ativo.is_(True))

    if tipo == "cliente":
        query = query.where(Pessoa.is_cliente.is_(True))
    elif tipo == "fornecedor":
        query = query.where(Pessoa.is_fornecedor.is_(True))
    elif tipo == "funcionario":
        query = query.where(Pessoa.is_funcionario.is_(True))

    if termo:
        t = termo.strip()
        query = query.where(
            or_(
                Pessoa.nome.ilike(f"%{t}%"),
                Pessoa.cpf_cnpj.ilike(f"%{t}%"),
                Pessoa.email.ilike(f"%{t}%"),
                Pessoa.telefone.ilike(f"%{t}%"),
            )
        )

    pessoas = list(db.scalars(query.order_by(Pessoa.nome.asc()).limit(limite_ajustado)).all())

    resultado = []
    for p in pessoas:
        tipos = []
        if p.is_cliente: tipos.append("Cliente")
        if p.is_fornecedor: tipos.append("Fornecedor")
        if p.is_funcionario: tipos.append("Funcionário")

        role_nome = None
        if p.role_id:
            role = db.get(Role, p.role_id)
            if role: role_nome = role.nome

        resultado.append({
            "id": p.id,
            "nome": p.nome,
            "tipos": tipos,
            "cpf_cnpj": p.cpf_cnpj,
            "email": p.email,
            "telefone": p.telefone,
            "cargo": role_nome,
        })

    return {
        "total_encontrados": len(resultado),
        "pessoas": resultado,
    }


@skill(
    name="detalhar_pessoa",
    description="Obtém os dados cadastrais completos de uma pessoa/cliente/fornecedor específico.",
    parameters={
        "type": "object",
        "properties": {
            "pessoa_id": {
                "type": "integer",
                "description": "ID numérico da pessoa",
            },
        },
        "required": ["pessoa_id"],
    },
)
def detalhar_pessoa(db: Session, pessoa_id: int) -> dict:
    p = db.get(Pessoa, pessoa_id)
    if not p:
        return {"erro": f"Pessoa com ID {pessoa_id} não encontrada."}

    tipos = []
    if p.is_cliente: tipos.append("Cliente")
    if p.is_fornecedor: tipos.append("Fornecedor")
    if p.is_funcionario: tipos.append("Funcionário")

    role_nome = None
    if p.role_id:
        role = db.get(Role, p.role_id)
        if role: role_nome = role.nome

    return {
        "id": p.id,
        "nome": p.nome,
        "tipos": tipos,
        "cpf_cnpj": p.cpf_cnpj,
        "email": p.email,
        "telefone": p.telefone,
        "cargo": role_nome,
        "ativo": p.ativo,
        "data_cadastro": p.data_cadastro.strftime("%d/%m/%Y") if p.data_cadastro else None,
    }
