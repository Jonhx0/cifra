"""Mede o tempo de derivação da chave; é uma ferramenta separada do aplicativo."""

import platform
import statistics
import time

import cryptography
from cryptography.hazmat.backends.openssl import backend

from core import cripto

# A primeira execução aquece o processo; as demais entram no cálculo.
AMOSTRAS = 6
SENHA = "senha-mestra-benchmark"


def _nome_processador():
    if platform.system() == "Windows":
        import winreg

        try:
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            ) as chave:
                nome, _ = winreg.QueryValueEx(chave, "ProcessorNameString")
        except OSError:
            pass
        else:
            return nome.strip()

    return platform.processor() or "não identificado"


iteracoes = cripto.ITERACOES
salt = cripto.gerar_salt()
tempos = []

print(f"Sistema: {platform.system()} {platform.release()}, versão {platform.version()} ({platform.machine()}).")
print(f"Processador: {_nome_processador()}.")
print(f"Python {platform.python_version()}, cryptography {cryptography.__version__}.")
print(f"Implementação criptográfica: {backend.openssl_version_text()}.")
print(f"PBKDF2 com {iteracoes:,} iterações.")

# Mede apenas o tempo gasto para derivar a chave, em milissegundos.
for numero in range(AMOSTRAS):
    inicio = time.perf_counter()

    cripto.derivar_chave(
        SENHA,
        salt,
        iteracoes,
    )

    fim = time.perf_counter()

    tempo_ms = (fim - inicio) * 1000
    tempos.append(tempo_ms)

    print(f"Execução {numero + 1}: {tempo_ms:.2f} ms.")

# Descarta o aquecimento antes de calcular média e mediana.
validos = tempos[1:]

print()
print(f"Média: {statistics.mean(validos):.2f} ms.")
print(f"Mediana: {statistics.median(validos):.2f} ms.")
