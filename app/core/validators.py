import re


def limpar_numeros(valor: str | None) -> str:
    """Remove todos os caracteres nao numericos."""
    if not valor:
        return ""
    return re.sub(r'\D', '', str(valor))


def validar_cpf(cpf: str) -> bool:
    """Valida CPF de acordo com o algoritmo oficial da Receita Federal."""
    numeros = limpar_numeros(cpf)
    if len(numeros) != 11:
        return False
    if numeros == numeros[0] * 11:
        return False

    # Primeiro digito verificador
    soma = sum(int(numeros[i]) * (10 - i) for i in range(9))
    resto = (soma * 10) % 11
    digito1 = 0 if resto == 10 or resto == 11 else resto
    if digito1 != int(numeros[9]):
        return False

    # Segundo digito verificador
    soma = sum(int(numeros[i]) * (11 - i) for i in range(10))
    resto = (soma * 10) % 11
    digito2 = 0 if resto == 10 or resto == 11 else resto
    if digito2 != int(numeros[10]):
        return False

    return True


def validar_cnpj(cnpj: str) -> bool:
    """Valida CNPJ de acordo com o algoritmo oficial da Receita Federal."""
    numeros = limpar_numeros(cnpj)
    if len(numeros) != 14:
        return False
    if numeros == numeros[0] * 14:
        return False

    pesos1 = [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    soma1 = sum(int(numeros[i]) * pesos1[i] for i in range(12))
    resto1 = soma1 % 11
    digito1 = 0 if resto1 < 2 else 11 - resto1
    if digito1 != int(numeros[12]):
        return False

    pesos2 = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]
    soma2 = sum(int(numeros[i]) * pesos2[i] for i in range(13))
    resto2 = soma2 % 11
    digito2 = 0 if resto2 < 2 else 11 - resto2
    if digito2 != int(numeros[13]):
        return False

    return True


def validar_cpf_cnpj(doc: str | None) -> bool:
    """Valida CPF ou CNPJ com base na quantidade de digitos numericos."""
    if doc is None:
        return True
    texto = str(doc).strip()
    if not texto:
        return True
    numeros = limpar_numeros(texto)
    if not numeros:
        return False
    if len(numeros) == 11:
        return validar_cpf(numeros)
    if len(numeros) == 14:
        return validar_cnpj(numeros)
    return False


def validar_telefone(telefone: str | None) -> bool:
    """Valida telefone celular (11 digitos) ou fixo (10 digitos)."""
    if telefone is None:
        return True
    texto = str(telefone).strip()
    if not texto:
        return True
    numeros = limpar_numeros(texto)
    if not numeros:
        return False
    if len(numeros) not in (10, 11):
        return False
    # DDD deve ser valido no Brasil (11 a 99)
    ddd = int(numeros[:2])
    if ddd < 11 or ddd > 99:
        return False
    # Celular com 11 digitos deve comecar com 9 no terceiro digito
    if len(numeros) == 11 and numeros[2] != '9':
        return False
    return True


def validar_cep(cep: str | None) -> bool:
    """Valida CEP com 8 digitos numericos."""
    if cep is None:
        return True
    texto = str(cep).strip()
    if not texto:
        return True
    numeros = limpar_numeros(texto)
    if not numeros:
        return False
    return len(numeros) == 8
