"""Testa o tamanho, a composição e a variação das senhas geradas."""

import pytest

from core import auth, gerador

def test_comprimento_padrao_16():
    """Confere que o gerador usa 16 caracteres quando o tamanho não é informado."""
    senha = gerador.gerar_senha()
    assert len(senha) == 16

def test_respeita_comprimento_informado():
    """Confere que o gerador respeita o tamanho solicitado."""
    senha = gerador.gerar_senha(24)
    assert len(senha) == 24

def test_recusa_comprimento_menor_que_12():
    """Confere que o gerador rejeita senhas abaixo do mínimo permitido."""
    with pytest.raises(ValueError):
        gerador.gerar_senha(11)

def test_senha_tem_todos_os_tipos_obrigatorios():
    """Confere a presença de maiúsculas, minúsculas, números e símbolos."""
    senha = gerador.gerar_senha()

    assert any(c.isupper() for c in senha)
    assert any(c.islower() for c in senha)
    assert any(c.isdigit() for c in senha)
    assert any(c in gerador.SIMBOLOS for c in senha)

def test_senha_gerada_considerada_forte():
    """Confere a integração entre o gerador e o indicador de força."""
    senha = gerador.gerar_senha()
    assert auth.avaliar_forca(senha).nivel == auth.FORTE

def test_geracoes_sucessivas_nao_sao_iguais():
    """Verifica que uma amostra de senhas não contém apenas um resultado repetido."""
    senhas = {gerador.gerar_senha() for _ in range(20)}
    assert len(senhas) > 1
