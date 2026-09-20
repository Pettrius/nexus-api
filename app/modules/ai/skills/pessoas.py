"""Skills do Agente de IA para pesquisa de Clientes, Fornecedores e Pessoas."""
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.permissions import Permissao
from app.modules.ai.skills.base import skill
from app.modules.pessoas.models import Pessoa, Role


@skill(
    name="buscar_pessoas",
    permissao=Permissao.PESSOAS_LER,
    description="Pesquisa clientes, fornecedores e colaboradores cadastrados por nome, CPF/CNPJ, e-mail, telefone ou cidade.",
    parameters={
        "type": "object",
        "properties": {
            "termo": {
                "type": "string",
                "description": "Texto a buscar (nome, documento, e-mail, telefone, bairro ou cidade)",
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
                Pessoa.cidade.ilike(f"%{t}%"),
                Pessoa.bairro.ilike(f"%{t}%"),
            )
        )

    pessoas = list(db.scalars(query.order_by(Pessoa.nome.asc()).limit(limite_ajustado)).all())

    resultado = []
    for p in pessoas:
        tipos = []
        if p.is_cliente:
            tipos.append("Cliente")
        if p.is_fornecedor:
            tipos.append("Fornecedor")
        if p.is_funcionario:
            tipos.append("Funcionário")

        role_nome = None
        if p.role_id:
            role = db.get(Role, p.role_id)
            if role:
                role_nome = role.nome

        cidade_uf = None
        if p.cidade:
            cidade_uf = f"{p.cidade}/{p.uf}" if p.uf else p.cidade

        resultado.append({
            "id": p.id,
            "nome": p.nome,
            "tipos": tipos,
            "cpf_cnpj": p.cpf_cnpj,
            "email": p.email,
            "telefone": p.telefone,
            "cidade": cidade_uf,
            "cargo": role_nome,
        })

    return {
        "total_encontrados": len(resultado),
        "pessoas": resultado,
    }


@skill(
    name="detalhar_pessoa",
    permissao=Permissao.PESSOAS_LER,
    description="Obtém os dados cadastrais completos (incluindo endereço e contato) de uma pessoa/cliente/fornecedor específico.",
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
    if p.is_cliente:
        tipos.append("Cliente")
    if p.is_fornecedor:
        tipos.append("Fornecedor")
    if p.is_funcionario:
        tipos.append("Funcionário")

    role_nome = None
    if p.role_id:
        role = db.get(Role, p.role_id)
        if role:
            role_nome = role.nome

    endereco_formatado = None
    if p.logradouro or p.cidade or p.cep:
        partes = []
        if p.logradouro:
            logr = p.logradouro
            if p.numero:
                logr += f", {p.numero}"
            if p.complemento:
                logr += f" ({p.complemento})"
            partes.append(logr)
        if p.bairro:
            partes.append(f"Bairro: {p.bairro}")
        if p.cidade:
            cid = p.cidade
            if p.uf:
                cid += f" - {p.uf}"
            partes.append(cid)
        if p.cep:
            partes.append(f"CEP: {p.cep}")
        endereco_formatado = " • ".join(partes)

    return {
        "id": p.id,
        "nome": p.nome,
        "tipos": tipos,
        "cpf_cnpj": p.cpf_cnpj,
        "email": p.email,
        "telefone": p.telefone,
        "endereco_formatado": endereco_formatado,
        "cep": p.cep,
        "logradouro": p.logradouro,
        "numero": p.numero,
        "complemento": p.complemento,
        "bairro": p.bairro,
        "cidade": p.cidade,
        "uf": p.uf,
        "cargo": role_nome,
        "ativo": p.ativo,
        "data_cadastro": p.data_cadastro.strftime("%d/%m/%Y") if p.data_cadastro else None,
    }
