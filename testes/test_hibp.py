"""Testa o protocolo HIBP com respostas simuladas, sem acesso à internet."""

import pytest
import requests

from core import hibp

def test_hash_senha_em_sha1_maiusculo():
    """Confere o hash usado pelo protocolo HIBP com um valor conhecido."""
    resultado = hibp._hash_senha("password")
    assert resultado == "5BAA61E4C9B93F3F0682250B6CF8331B7EE68FD8"

def test_separar_hash_em_prefixo_e_sufixo():
    """Confere a separação entre a parte enviada e a parte comparada localmente."""
    hash_completo = "ABCDE1234567890"

    prefixo, sufixo = hibp._separar_hash(hash_completo)

    assert prefixo == "ABCDE"
    assert sufixo == "1234567890"

def test_buscar_sufixo_encontrado():
    """Confere a contagem retornada quando o sufixo aparece na resposta."""
    resposta = (
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA:10\n"
        "BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB:25\n"
        "CCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCC:3\n"
    )

    resultado = hibp._buscar_sufixo(resposta, "BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB")
    assert resultado == 25

def test_buscar_sufixo_nao_encontrado():
    """Confere o retorno zero quando uma resposta válida não contém o sufixo."""
    resposta = (
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA:10\n"
        "BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB:25\n"
    )

    resultado = hibp._buscar_sufixo(resposta, "CCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCC")
    assert resultado == 0

def test_linha_invalida_recusa_resposta():
    """Confere que uma linha malformada invalida a resposta inteira."""
    resposta = (
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA:10\n"
        "linha-invalida\n"
        "BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB:25\n"
    )

    with pytest.raises(hibp.ErroHIBP):
        hibp._buscar_sufixo(resposta, "BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB")


def test_contagem_invalida_vira_erro_hibp():
    """Confere que uma quantidade inválida produz um erro conhecido."""
    resposta = "BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB:nao-e-numero\n"

    with pytest.raises(hibp.ErroHIBP):
        hibp._buscar_sufixo(resposta, "BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB")

def test_consulta_envia_apenas_prefixo(monkeypatch):
    """Confere endereço, cabeçalhos e limite de espera da requisição."""
    chamada = {}

    class RespostaFalsa:
        """Substitui uma resposta HTTP por dados conhecidos durante o teste."""
        text = "SUFIXO:42"

        def raise_for_status(self):
            """Simula uma resposta HTTP bem-sucedida sem lançar erro."""
            pass

    def get_falso(url, headers, timeout):
        """Substitui a chamada de rede para conferir seus argumentos ou simular uma falha."""
        chamada["url"] = url
        chamada["headers"] = headers
        chamada["timeout"] = timeout
        return RespostaFalsa()

    monkeypatch.setattr(hibp.requests, "get", get_falso)
    resposta = hibp._consultar_prefixo("ABCDE")

    assert resposta == "SUFIXO:42"
    assert chamada["url"] == hibp.URL_BASE + "ABCDE"
    assert chamada["headers"]["Add-Padding"] == "true"
    assert chamada["timeout"] == hibp.TIMEOUT

def test_erro_de_rede_vira_erro_hibp(monkeypatch):
    """Confere a tradução de uma falha de rede para o erro usado pela interface."""
    def get_falso(*args, **kwargs):
        """Substitui a chamada de rede para conferir seus argumentos ou simular uma falha."""
        raise requests.RequestException("falha")

    monkeypatch.setattr(hibp.requests, "get", get_falso)

    with pytest.raises(hibp.ErroHIBP):
        hibp._consultar_prefixo("ABCDE")

@pytest.mark.parametrize(
    ("falha", "mensagem"),
    [
        (requests.exceptions.Timeout, "tempo de espera"),
        (requests.exceptions.SSLError, "conexão HTTPS segura"),
        (requests.exceptions.ConnectionError, "Não foi possível conectar"),
        (FileNotFoundError, "arquivo interno necessário"),
    ],
)
def test_erro_de_consulta_distingue_a_causa_sem_expor_o_erro_original(monkeypatch, falha, mensagem):
    def get_falso(*args, **kwargs):
        raise falha("detalhe interno ABCDE")

    monkeypatch.setattr(hibp.requests, "get", get_falso)
    with pytest.raises(hibp.ErroHIBP, match=mensagem) as erro:
        hibp._consultar_prefixo("ABCDE")

    assert "detalhe interno ABCDE" not in str(erro.value)


def test_falha_http_informa_o_codigo_sem_expor_o_endereco(monkeypatch):
    resposta = requests.Response()
    resposta.status_code = 503
    resposta.url = hibp.URL_BASE + "ABCDE"
    monkeypatch.setattr(hibp.requests, "get", lambda *args, **kwargs: resposta)

    with pytest.raises(hibp.ErroHIBP, match="HTTP 503") as erro:
        hibp._consultar_prefixo("ABCDE")

    assert "ABCDE" not in str(erro.value)


def test_verificar_senha_retorna_quantidade(monkeypatch):
    """Confere a consulta completa usando uma resposta simulada."""
    hash_completo = hibp._hash_senha("password")
    prefixo, sufixo = hibp._separar_hash(hash_completo)

    resposta_falsa = (
        f"AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA:1\n"
        f"{sufixo}:12345\n"
        f"BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB:20\n"
    )

    def consultar_falso(prefixo_recebido):
        """Fornece uma resposta conhecida sem acessar a internet."""
        assert prefixo_recebido == prefixo
        return resposta_falsa

    monkeypatch.setattr(
        hibp,
        "_consultar_prefixo",
        consultar_falso,
    )

    resultado = hibp.verificar_senha("password")

    assert resultado == 12345

def test_verificar_senha_nao_encontrada_retorna_zero(monkeypatch):
    """Confere o retorno sem ocorrências para uma resposta válida simulada."""
    def consultar_falso(prefixo):
        """Fornece uma resposta conhecida sem acessar a internet."""
        return "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA:10\nBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB:20\n"

    monkeypatch.setattr(
        hibp,
        "_consultar_prefixo",
        consultar_falso,
    )

    resultado = hibp.verificar_senha("senha-que-nao-esta-na-resposta")

    assert resultado == 0
