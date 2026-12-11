from ctypes import addressof, create_string_buffer
from types import SimpleNamespace
from tkinter import TclError
from unittest.mock import Mock, call

import pytest

from ui import clipboard


def atalhos_campo(mascarado=False, selecionado=True, estado="normal", copia_sucede=True):
    atalhos = {}
    campo = SimpleNamespace(
        cget=lambda _: "•" if mascarado else "",
        bind=lambda evento, callback: atalhos.update({evento: callback}),
    )
    entrada = SimpleNamespace(
        selection_present=lambda: selecionado,
        cget=lambda _: estado,
        tk=SimpleNamespace(call=Mock(return_value="trecho")),
        delete=Mock(),
    )
    copiar = Mock(return_value=copia_sucede)
    clipboard.vincular_copia_sensivel(campo, copiar)
    return atalhos, SimpleNamespace(widget=entrada), copiar


def test_copia_nativa_usa_a_selecao_e_mantem_o_campo():
    atalhos, evento, copiar = atalhos_campo()
    assert atalhos["<<Copy>>"](evento) == "break"
    copiar.assert_called_once_with("trecho")
    evento.widget.delete.assert_not_called()
    assert "<<Paste>>" not in atalhos


@pytest.mark.parametrize("copia_sucede", [True, False])
def test_recorte_nativo_so_remove_texto_se_copiar(copia_sucede):
    atalhos, evento, copiar = atalhos_campo(copia_sucede=copia_sucede)
    assert atalhos["<<Cut>>"](evento) == "break"
    copiar.assert_called_once_with("trecho")
    if copia_sucede:
        evento.widget.delete.assert_called_once_with("sel.first", "sel.last")
    else:
        evento.widget.delete.assert_not_called()


@pytest.mark.parametrize("atalho", ["<<Copy>>", "<<Cut>>"])
def test_senha_mascarada_mantem_comportamento_nativo(atalho):
    atalhos, evento, copiar = atalhos_campo(mascarado=True)
    assert atalhos[atalho](evento) is None
    copiar.assert_not_called()


def test_sem_selecao_no_clipboard_tk_encerra_a_limpeza(monkeypatch):
    janela = SimpleNamespace(
        clipboard_get=Mock(side_effect=TclError("CLIPBOARD selection doesn't exist or form \"STRING\" not defined")),
        clipboard_clear=Mock(),
        after=Mock(return_value="retry"),
    )
    aviso = Mock()
    controle = clipboard.ClipboardTemporario(janela, aviso)
    controle.hash = controle._hash("segredo")
    monkeypatch.setattr(clipboard, "_WINDOWS", False)

    assert controle.limpar()
    janela.after.assert_not_called()
    assert controle.hash is None
    janela.clipboard_clear.assert_not_called()
    aviso.assert_not_called()


@pytest.fixture
def clipboard_windows(monkeypatch):
    chamadas = Mock()
    chamadas.OpenClipboard.return_value = True
    chamadas.CloseClipboard.return_value = True
    chamadas.EmptyClipboard.return_value = True
    chamadas.IsClipboardFormatAvailable.return_value = True
    chamadas.GetClipboardData.return_value = 17
    janela = Mock()
    janela.winfo_id.return_value = 123
    controle = clipboard.ClipboardTemporario(janela, Mock())
    monkeypatch.setattr(clipboard, "_WINDOWS", True)
    monkeypatch.setattr(clipboard, "_api_clipboard_windows", lambda: (chamadas, chamadas))
    assert controle.copiar("sênha 🦉\nlinha")
    return controle, janela, chamadas


@pytest.mark.parametrize("sufixo", ["", " texto novo"])
def test_windows_compara_e_limpa_na_mesma_abertura(clipboard_windows, sufixo):
    controle, janela, chamadas = clipboard_windows
    dados = create_string_buffer(("sênha 🦉\r\nlinha" + sufixo + "\0").encode("utf-16-le"))
    chamadas.GlobalLock.return_value = addressof(dados)
    chamadas.GlobalSize.return_value = len(dados)

    assert controle.limpar()
    esperadas = [
        call.OpenClipboard(123), call.IsClipboardFormatAvailable(13), call.GetClipboardData(13),
        call.GlobalSize(17), call.GlobalLock(17), call.GlobalUnlock(17),
    ]
    if not sufixo:
        esperadas.append(call.EmptyClipboard())
    assert chamadas.mock_calls == esperadas + [call.CloseClipboard()]
    janela.clipboard_get.assert_not_called()
    janela.clipboard_clear.assert_called_once()
    assert controle.hash is None


def test_windows_sem_texto_preserva_outros_formatos(clipboard_windows):
    controle, janela, chamadas = clipboard_windows
    chamadas.IsClipboardFormatAvailable.return_value = False

    assert controle.limpar()
    assert chamadas.mock_calls == [call.OpenClipboard(123), call.IsClipboardFormatAvailable(13), call.CloseClipboard()]
    janela.after.assert_called_once()
    assert controle.hash is None


@pytest.mark.parametrize("falha", ["OpenClipboard", "GetClipboardData", "GlobalLock", "EmptyClipboard"])
def test_windows_falha_temporaria_preserva_limpeza_pendente(clipboard_windows, falha):
    controle, janela, chamadas = clipboard_windows
    dados = create_string_buffer("sênha 🦉\r\nlinha\0".encode("utf-16-le"))
    chamadas.GlobalLock.return_value = addressof(dados)
    chamadas.GlobalSize.return_value = len(dados)
    getattr(chamadas, falha).return_value = 0

    assert not controle.limpar()
    assert controle.hash is not None
    janela.after.assert_called_with(1000, controle.limpar)
    assert chamadas.CloseClipboard.called is (falha != "OpenClipboard")
