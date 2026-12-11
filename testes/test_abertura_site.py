"""Verifica os endereços enviados ao navegador sem abri-lo de verdade."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from ui.detalhe_credencial import TelaDetalheCredencial


@pytest.mark.parametrize(
    ("site", "endereco"),
    [
        (
            "exemplo.invalid/pagina?destino=https://outro.invalid",
            "https://exemplo.invalid/pagina?destino=https://outro.invalid",
        ),
        ("exemplo.invalid:8443/pagina", "https://exemplo.invalid:8443/pagina"),
        ("http://exemplo.invalid/pagina", "http://exemplo.invalid/pagina"),
    ],
)
def test_abrir_site_detecta_o_esquema_no_inicio(site, endereco, monkeypatch):
    tela = SimpleNamespace(campo_site=Mock(), _mensagem=Mock())
    tela.campo_site.get.return_value = site
    abrir = Mock(return_value=True)
    monkeypatch.setattr("ui.detalhe_credencial.webbrowser.open", abrir)

    TelaDetalheCredencial._abrir_site(tela)

    abrir.assert_called_once_with(endereco)
    tela._mensagem.assert_called_once_with("")
