"""Testa a derivação de chaves e a detecção de dados cifrados inválidos."""

import pytest

from core import cripto


SENHA = "senha-mestra-de-teste"
AAD = b"42"


# Iterações menores deixam os testes rápidos; o custo real é medido em medir.py.
RAPIDO = 1_000


def test_salt_tem_o_tamanho_definido():
    """Confere o tamanho do salt gerado."""
    assert len(cripto.gerar_salt()) == cripto.TAMANHO_SALT


def test_salt_nunca_se_repete():
    """Verifica que não há repetição de salt na amostra gerada pelo teste."""
    salts = {cripto.gerar_salt() for _ in range(100)}
    assert len(salts) == 100


def test_mesma_senha_e_mesmo_salt_geram_a_mesma_chave():
    """Confere a repetibilidade da derivação com os mesmos parâmetros."""
    salt = cripto.gerar_salt()
    a = cripto.derivar_chave(SENHA, salt, RAPIDO)
    b = cripto.derivar_chave(SENHA, salt, RAPIDO)
    assert a == b
    assert len(a) == cripto.TAMANHO_CHAVE


def test_salts_diferentes_geram_chaves_diferentes():
    """Confere que mudar o salt muda a chave derivada."""
    a = cripto.derivar_chave(SENHA, cripto.gerar_salt(), RAPIDO)
    b = cripto.derivar_chave(SENHA, cripto.gerar_salt(), RAPIDO)
    assert a != b


def test_iteracoes_diferentes_geram_chaves_diferentes():
    """Confere que o número de iterações faz parte da derivação da chave."""
    salt = cripto.gerar_salt()
    a = cripto.derivar_chave(SENHA, salt, 1_000)
    b = cripto.derivar_chave(SENHA, salt, 2_000)
    assert a != b


def test_ida_e_volta():
    """Confere que decifrar o conteúdo cifrado recupera os dados originais."""
    chave = cripto.derivar_chave(SENHA, cripto.gerar_salt(), RAPIDO)
    original = b'{"cor": "verde", "n": 3}'
    assert cripto.decifrar(chave, cripto.cifrar(chave, original, AAD), AAD) == original


def test_cifrar_duas_vezes_produz_bytes_diferentes():
    """Confere que novos nonces geram cifras diferentes para o mesmo conteúdo."""
    chave = cripto.derivar_chave(SENHA, cripto.gerar_salt(), RAPIDO)
    assert cripto.cifrar(chave, b"igual", AAD) != cripto.cifrar(chave, b"igual", AAD)


def test_chave_errada_nao_decifra():
    """Confere que outra chave não recupera os dados cifrados."""
    salt = cripto.gerar_salt()
    certa = cripto.derivar_chave(SENHA, salt, RAPIDO)
    errada = cripto.derivar_chave("outra-senha", salt, RAPIDO)
    blob = cripto.cifrar(certa, b"conteudo", AAD)
    with pytest.raises(cripto.FalhaDeAutenticacao):
        cripto.decifrar(errada, blob, AAD)


def test_aad_trocado_nao_decifra():
    """Confere que mudar o identificador associado invalida a cifra."""
    chave = cripto.derivar_chave(SENHA, cripto.gerar_salt(), RAPIDO)
    blob = cripto.cifrar(chave, b"conteudo", b"3")
    with pytest.raises(cripto.FalhaDeAutenticacao):
        cripto.decifrar(chave, blob, b"4")


def test_byte_alterado_nao_decifra():
    """Confere que alterar um byte é detectado antes de liberar o conteúdo."""
    chave = cripto.derivar_chave(SENHA, cripto.gerar_salt(), RAPIDO)
    blob = bytearray(cripto.cifrar(chave, b"conteudo", AAD))
    blob[-1] ^= 1
    with pytest.raises(cripto.FalhaDeAutenticacao):
        cripto.decifrar(chave, bytes(blob), AAD)
