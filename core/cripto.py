"""Deriva a chave da senha mestra e cifra ou decifra os dados do cofre."""

import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

# Custo de derivação adotado para novas contas.
ITERACOES = 2_400_000
# Limite de leitura para impedir parâmetros corrompidos de bloquear a derivação.
MAX_ITERACOES = 10_000_000

# Tamanhos em bytes: chave AES-256, salt e nonce do GCM.
TAMANHO_CHAVE = 32
TAMANHO_SALT = 16
TAMANHO_NONCE = 12

class FalhaDeAutenticacao(Exception):
    """Indica que a chave ou o conteúdo cifrado não pôde ser validado."""


def gerar_salt() -> bytes:
    """Cria bytes aleatórios para que contas com a mesma senha tenham chaves diferentes."""
    return os.urandom(TAMANHO_SALT)


def derivar_chave(senha_mestra: str, salt: bytes,
                  iteracoes: int = ITERACOES) -> bytes:
    """Transforma a senha mestra em uma chave de 32 bytes usando PBKDF2 e o salt da conta."""
    if type(iteracoes) is not int or not 1 <= iteracoes <= MAX_ITERACOES:
        raise ValueError("Número de iterações fora do intervalo aceito.")
    kdf = PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=TAMANHO_CHAVE,
        salt=salt,
        iterations=iteracoes,
    )
    return kdf.derive(senha_mestra.encode("utf-8"))


def cifrar(chave: bytes, dados: bytes, aad: bytes) -> bytes:
    """Cifra os dados e junta o nonce ao resultado; o AAD vincula o conteúdo ao seu registro."""
    # Um novo nonce aleatório torna a repetição improvável; não é garantia absoluta.
    nonce = os.urandom(TAMANHO_NONCE)
    aesgcm = AESGCM(chave)
    cifrado = aesgcm.encrypt(nonce, dados, aad)
    return nonce + cifrado


def decifrar(chave: bytes, blob: bytes, aad: bytes) -> bytes:
    """Separa o nonce, verifica a autenticidade e devolve os dados somente se forem válidos."""
    # A cifra precisa conter o nonce e pelo menos os 16 bytes de autenticação.
    if not isinstance(blob, (bytes, bytearray)) or len(blob) < TAMANHO_NONCE + 16:
        raise FalhaDeAutenticacao("Não foi possível decifrar a credencial.")
    nonce = blob[:TAMANHO_NONCE]
    cifrado = blob[TAMANHO_NONCE:]
    aesgcm = AESGCM(chave)
    try:
        return aesgcm.decrypt(nonce, cifrado, aad)
    except InvalidTag as erro:
        raise FalhaDeAutenticacao(
            "Não foi possível decifrar a credencial."
        ) from erro
