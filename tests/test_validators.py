"""Testes unitários puros para o módulo de validadores de documentos, telefones e CEP."""
from app.core import validators

# ── Limpeza de Números ────────────────────────────────────────────────────────

def test_limpar_numeros_com_pontuacao():
    assert validators.limpar_numeros("123.456.789-00") == "12345678900"


def test_limpar_numeros_com_texto_vazio_ou_nulo():
    assert validators.limpar_numeros(None) == ""
    assert validators.limpar_numeros("") == ""


# ── Validação de CPF ─────────────────────────────────────────────────────────

def test_validar_cpf_valido_com_e_sem_mascara():
    assert validators.validar_cpf("52998224725") is True
    assert validators.validar_cpf("529.982.247-25") is True


def test_validar_cpf_tamanho_incorreto():
    assert validators.validar_cpf("123456789") is False
    assert validators.validar_cpf("123456789012") is False


def test_validar_cpf_digitos_repetidos():
    assert validators.validar_cpf("111.111.111-11") is False
    assert validators.validar_cpf("00000000000") is False


def test_validar_cpf_digito_verificador_invalido():
    # 52998224725 é válido; trocando o último dígito
    assert validators.validar_cpf("52998224720") is False


def test_validar_cpf_primeiro_digito_verificador_invalido():
    # 52998224725 é válido; trocando o nono dígito (primeiro verificador)
    assert validators.validar_cpf("52998224715") is False


# ── Validação de CNPJ ────────────────────────────────────────────────────────

def test_validar_cnpj_valido():
    # CNPJ válido de teste oficial
    assert validators.validar_cnpj("11.222.333/0001-81") is True
    assert validators.validar_cnpj("11222333000181") is True


def test_validar_cnpj_tamanho_incorreto():
    assert validators.validar_cnpj("1122233300018") is False


def test_validar_cnpj_digitos_repetidos():
    assert validators.validar_cnpj("00000000000000") is False
    assert validators.validar_cnpj("11111111111111") is False


def test_validar_cnpj_digito_verificador_invalido():
    assert validators.validar_cnpj("11.222.333/0001-99") is False


# ── Validador Unificado CPF/CNPJ ─────────────────────────────────────────────

def test_validar_cpf_cnpj_nulo_ou_vazio_e_permitido():
    assert validators.validar_cpf_cnpj(None) is True
    assert validators.validar_cpf_cnpj("   ") is True


def test_validar_cpf_cnpj_somente_letras_retorna_falso():
    assert validators.validar_cpf_cnpj("somenteletras") is False


def test_validar_cpf_cnpj_identifica_e_valida_ambos():
    assert validators.validar_cpf_cnpj("529.982.247-25") is True
    assert validators.validar_cpf_cnpj("11.222.333/0001-81") is True
    assert validators.validar_cpf_cnpj("12345") is False


# ── Validação de Telefone ────────────────────────────────────────────────────

def test_validar_telefone_celular_11_digitos_valido():
    assert validators.validar_telefone("(11) 98765-4321") is True


def test_validar_telefone_fixo_10_digitos_valido():
    assert validators.validar_telefone("(11) 3456-7890") is True


def test_validar_telefone_somente_letras_ou_tamanho_invalido():
    assert validators.validar_telefone("apenasletras") is False
    assert validators.validar_telefone("12345") is False


def test_validar_telefone_celular_sem_digito_nove_invalido():
    # 11 dígitos começando com 8 no 3º dígito
    assert validators.validar_telefone("11876543210") is False


def test_validar_telefone_ddd_invalido():
    # DDD 05 não existe
    assert validators.validar_telefone("(05) 98765-4321") is False


def test_validar_telefone_nulo_ou_vazio():
    assert validators.validar_telefone(None) is True
    assert validators.validar_telefone("") is True


# ── Validação de CEP ─────────────────────────────────────────────────────────

def test_validar_cep_valido():
    assert validators.validar_cep("37540-000") is True
    assert validators.validar_cep("37540000") is True


def test_validar_cep_invalido():
    assert validators.validar_cep("3754000") is False
    assert validators.validar_cep("375400000") is False
    assert validators.validar_cep("apenasletras") is False



def test_validar_cep_nulo_ou_vazio():
    assert validators.validar_cep(None) is True
    assert validators.validar_cep("   ") is True
