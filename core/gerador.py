"""Gera senhas aleatórias com pelo menos 12 caracteres e quatro tipos de caractere."""

import secrets
import string

COMP_MIN = 12
COMP_PADRAO = 16

MAIUSCULAS = string.ascii_uppercase
MINUSCULAS = string.ascii_lowercase
NUMEROS = string.digits
SIMBOLOS = string.punctuation

TODOS = MAIUSCULAS + MINUSCULAS + NUMEROS + SIMBOLOS

def gerar_senha(comprimento=COMP_PADRAO):
    """Sorteia os quatro tipos obrigatórios, completa o tamanho e embaralha com aleatoriedade segura."""
    if type(comprimento) is not int or comprimento < COMP_MIN:
        raise ValueError(
            f"O comprimento deve ser um número inteiro de pelo menos {COMP_MIN} caracteres."
        )

    # Garante os quatro grupos antes de sortear os caracteres restantes.
    caracteres = [
        secrets.choice(MAIUSCULAS),
        secrets.choice(MINUSCULAS),
        secrets.choice(NUMEROS),
        secrets.choice(SIMBOLOS),
    ]

    while len(caracteres) < comprimento:
        caracteres.append(secrets.choice(TODOS))

    # Mistura as posições para que os grupos obrigatórios não fiquem sempre no início.
    secrets.SystemRandom().shuffle(caracteres)

    return "".join(caracteres)
