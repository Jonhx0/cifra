"""Controla cadastro, login, força da senha e duração da sessão aberta."""

import math
import re
import string
import time
from dataclasses import dataclass, field

from core import cripto, db

# A avaliação informa a força; a senha mestra fraca não é bloqueada no cadastro.
MINIMO_RECOMENDADO = 12

MINIMO_ABSOLUTO = 8

# Três falhas seguidas bloqueiam novas tentativas por 30 segundos.
MAX_TENTATIVAS = 3
SEGUNDOS_BLOQUEIO = 30

SIMBOLOS = set(string.punctuation)

DICA_PADRAO = "Inclua maiúsculas, números e símbolos para aumentar a segurança da senha."

FRACA = "fraca"
MEDIA = "media"
FORTE = "forte"

class ContaBloqueada(Exception):
    """Informa que novas tentativas de login precisam aguardar."""
    def __init__(self, segundos_restantes):
        """Guarda o tempo restante e monta a mensagem de bloqueio."""
        self.segundos_restantes = segundos_restantes
        super().__init__(
            f"Muitas tentativas incorretas. "
            f"Tente novamente em {segundos_restantes} segundos."
        )

class SessaoFechada(Exception):
    """Impede o uso da chave depois que a sessão foi encerrada."""

@dataclass(frozen=True)
class Forca:
    """Guarda a classificação, os critérios atendidos e a dica da senha."""
    nivel: str
    pontos: int
    criterios: dict
    dica: str

    @property
    def proporcao(self):
        """Converte os cinco critérios em um valor de zero a um para a barra de força."""
        return self.pontos / 5

def avaliar_forca(senha):
    """Classifica a senha pelo tamanho e pelos tipos de caractere que ela contém."""
    criterios = {
        "comprimento": len(senha) >= MINIMO_RECOMENDADO,
        "maiuscula": any(c.isupper() for c in senha),
        "minuscula": any(c.islower() for c in senha),
        "numero": any(c.isdigit() for c in senha),
        "simbolo": any(c in SIMBOLOS for c in senha),
    }
    pontos = sum(criterios.values())

    if len(senha) < MINIMO_ABSOLUTO:
        nivel = FRACA
    elif pontos <= 2:
        nivel = FRACA
    elif pontos <= 4:
        nivel = MEDIA
    else:
        nivel = FORTE

    return Forca(nivel=nivel, pontos=pontos, criterios=criterios, dica="" if nivel == FORTE else DICA_PADRAO)

@dataclass
class ControleDeTentativas:
    """Conta falhas de login e controla o tempo de bloqueio com um relógio monotônico."""
    limite: int = MAX_TENTATIVAS
    espera: float = SEGUNDOS_BLOQUEIO
    relogio: callable = time.monotonic
    falhas: int = 0
    bloqueado_ate: float = 0.0

    def segundos_restantes(self):
        """Calcula quanto falta para liberar o login, arredondando para cima."""
        restante = max(0.0, self.bloqueado_ate - self.relogio())
        return math.ceil(restante)

    def esta_bloqueado(self):
        """Informa se o prazo de bloqueio ainda não terminou."""
        return self.segundos_restantes() > 0

    def registrar_falha(self):
        """Conta uma tentativa incorreta e inicia a espera quando o limite é atingido."""
        self.falhas += 1
        if self.falhas >= self.limite:
            self.bloqueado_ate = self.relogio() + self.espera
            self.falhas = 0
            return True
        return False

    def registrar_sucesso(self):
        """Limpa as falhas e o bloqueio depois de um login correto."""
        self.falhas = 0
        self.bloqueado_ate = 0.0

@dataclass
class Sessao:
    """Mantém a conexão, o usuário e a cópia apagável da chave enquanto o cofre está aberto."""
    conexao: object
    id_usuario: int
    _chave: bytearray = field(repr=False)
    aberta: bool = True

    @property
    def chave(self):
        """Entrega a chave apenas enquanto a sessão estiver aberta."""
        if not self.aberta:
            raise SessaoFechada("A sessão foi encerrada.")
        return self._chave

    def fechar(self):
        """Zera a cópia da chave guardada na sessão e impede seu uso posterior."""
        # Isto zera esta cópia; Python não permite garantir a limpeza de strings imutáveis.
        for i in range(len(self._chave)):
            self._chave[i] = 0
        self.aberta = False

def cadastrar(conexao, nome, email, senha_mestra, iteracoes=None):
    """Valida os campos obrigatórios, cria a conta e devolve uma sessão aberta."""
    if not nome.strip():
        raise ValueError("Informe o nome.")
    email = email.strip()
    if not email:
        raise ValueError("Informe o e-mail.")
    if not re.fullmatch(r"[^@\s]+@[^@\s]+", email):
        raise ValueError("Informe um e-mail válido.")
    if senha_mestra == "":
        raise ValueError("Informe a senha mestra.")

    id_usuario, chave = db.criar_usuario(
        conexao, nome, email, senha_mestra, iteracoes=iteracoes
    )
    return Sessao(conexao, id_usuario, bytearray(chave))

def autenticar(conexao, senha_mestra, controle=None):
    """Respeita o bloqueio, verifica a senha e abre uma sessão quando o login é válido."""
    if controle is None:
        controle = ControleDeTentativas()

    if controle.esta_bloqueado():
        raise ContaBloqueada(controle.segundos_restantes())

    try:
        id_usuario, chave = db.abrir_vault(conexao, senha_mestra)
    except cripto.FalhaDeAutenticacao:
        if controle.registrar_falha():
            raise ContaBloqueada(controle.segundos_restantes()) from None
        raise

    controle.registrar_sucesso()
    return Sessao(conexao, id_usuario, bytearray(chave))
