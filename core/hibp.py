"""Consulta vazamentos enviando somente o prefixo do hash da senha ao HIBP."""

import hashlib
import requests

URL_BASE = "https://api.pwnedpasswords.com/range/"
TIMEOUT = 5

# Solicita preenchimento extra na resposta para reduzir diferenças de tamanho.
HEADERS = {
    "User-Agent": "Cifra-Password-Manager",
    "Add-Padding": "true",
}

class ErroHIBP(Exception):
    """Indica falha de rede ou uma resposta inválida da consulta de vazamentos."""

def _hash_senha(senha):
    """Calcula o SHA-1 exigido pelo protocolo HIBP; ele não é usado para proteger o banco."""
    return hashlib.sha1(
        senha.encode("utf-8")
    ).hexdigest().upper()

def _separar_hash(hash_completo):
    """Separa os cinco caracteres enviados ao serviço do restante comparado localmente."""
    return hash_completo[:5], hash_completo[5:]

def _consultar_prefixo(prefixo):
    """Envia apenas o prefixo, limita a espera e converte falhas de rede em ErroHIBP."""
    try:
        resposta = requests.get(
            URL_BASE + prefixo,
            headers=HEADERS,
            timeout=TIMEOUT,
        )
        resposta.raise_for_status()

    except requests.exceptions.Timeout as erro:
        raise ErroHIBP("A consulta ao Have I Been Pwned excedeu o tempo de espera.") from erro
    except requests.exceptions.SSLError as erro:
        raise ErroHIBP("Não foi possível estabelecer uma conexão HTTPS segura com o Have I Been Pwned.") from erro
    except requests.exceptions.ConnectionError as erro:
        raise ErroHIBP("Não foi possível conectar ao Have I Been Pwned. Verifique a conexão.") from erro
    except requests.exceptions.HTTPError as erro:
        if erro.response is not None:
            raise ErroHIBP(f"O Have I Been Pwned respondeu com HTTP {erro.response.status_code}.") from erro
        raise ErroHIBP("O Have I Been Pwned retornou um erro HTTP.") from erro
    except FileNotFoundError as erro:
        raise ErroHIBP("Falta um arquivo interno necessário para a conexão segura com o Have I Been Pwned.") from erro
    except requests.RequestException as erro:
        raise ErroHIBP(
            "Não foi possível consultar o Have I Been Pwned."
        ) from erro

    return resposta.text

def _buscar_sufixo(resposta, sufixo_procurado):
    """Valida a resposta inteira e procura a quantidade de ocorrências do sufixo consultado."""
    # Zero só é aceito após validar todas as linhas da resposta.
    resultado = 0
    encontrou_linha = False
    vistos = set()
    for linha in resposta.splitlines():
        if not linha.strip():
            continue
        partes = linha.strip().split(":")
        if (
            len(partes) != 2
            or len(partes[0]) != 35
            or any(c not in "0123456789ABCDEF" for c in partes[0])
            or not partes[1].isascii()
            or not partes[1].isdigit()
        ):
            raise ErroHIBP("Resposta inválida do Have I Been Pwned.")
        encontrou_linha = True
        if partes[0] in vistos:
            raise ErroHIBP("Resposta duplicada do Have I Been Pwned.")
        vistos.add(partes[0])
        try:
            contagem = int(partes[1])
        except ValueError as erro:
            raise ErroHIBP("Contagem inválida do Have I Been Pwned.") from erro
        if partes[0] == sufixo_procurado:
            resultado = contagem
    if not encontrou_linha:
        raise ErroHIBP("Resposta vazia do Have I Been Pwned.")
    return resultado


def verificar_hash(hash_completo):
    """Consulta o prefixo de um hash já calculado e compara o sufixo no computador."""
    prefixo, sufixo = _separar_hash(hash_completo)
    resposta = _consultar_prefixo(prefixo)
    return _buscar_sufixo(resposta, sufixo)


def verificar_senha(senha):
    """Calcula o hash local e devolve a quantidade de vazamentos conhecidos."""
    return verificar_hash(_hash_senha(senha))
