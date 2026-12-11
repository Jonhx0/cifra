"""Consulta a API real apenas quando este arquivo é executado explicitamente pelo pytest."""

from core import hibp

def test_api_hibp_real():
    """Consulta uma senha pública conhecida para verificar a integração real com o serviço."""
    ocorrencias = hibp.verificar_senha("password")

    assert isinstance(ocorrencias, int)
    assert ocorrencias > 0
