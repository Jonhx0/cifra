"""Valida o acesso aos controles do login em uma janela Tk real."""

from contextlib import closing
from tkinter import TclError
from types import SimpleNamespace

import customtkinter as ctk
import pytest

from core import auth, db
from ui.login import TelaLogin


def _cabe_na_janela(widget, janela):
    x = widget.winfo_rootx() - janela.winfo_rootx()
    y = widget.winfo_rooty() - janela.winfo_rooty()
    return (
        0 <= x <= janela.winfo_width() - widget.winfo_width()
        and 0 <= y <= janela.winfo_height() - widget.winfo_height()
    )


@pytest.mark.parametrize(
    "geometria,escala,precisa_rolar", [("800x550", 1.5, True), ("1000x680", 1.0, False)]
)
def test_login_mantem_acesso_a_desbloqueio_e_recuperacao(tmp_path, geometria, escala, precisa_rolar):
    try:
        janela = ctk.CTk()
    except TclError as erro:
        pytest.skip(f"Tk indisponível: {erro}")
    ctk.set_widget_scaling(escala)
    janela.geometry(geometria)
    janela.clipboard_sensivel = SimpleNamespace(copiar=lambda _texto: None)
    sistema = janela.tk.call("tk", "windowingsystem")
    evento = "<Button-5>" if sistema == "x11" else "<MouseWheel>"
    parametros = {} if sistema == "x11" else {"delta": -120}
    sessoes = []
    recuperacoes = []

    try:
        with closing(db.conectar(tmp_path / "login.db")) as conexao:
            auth.cadastrar(conexao, "Titular", "login@example.invalid", "senha fictícia", iteracoes=1000).fechar()
            tela = TelaLogin(janela, conexao, db.obter_usuario(conexao), sessoes.append, lambda: recuperacoes.append(True))
            tela.pack(fill="both", expand=True)
            janela.update()

            if precisa_rolar:
                for _ in range(30):
                    tela.campo_senha.event_generate(evento, **parametros)
                janela.update()
            else:
                cartao = tela.campo_senha.master
                x = cartao.winfo_rootx() - janela.winfo_rootx()
                y = cartao.winfo_rooty() - janela.winfo_rooty()
                assert abs(2 * x + cartao.winfo_width() - janela.winfo_width()) <= 2
                assert abs(2 * y + cartao.winfo_height() - janela.winfo_height()) <= 2

            assert _cabe_na_janela(tela.botao_entrar, janela)
            assert _cabe_na_janela(tela.botao_recuperar, janela)
            assert bool(tela._area_formulario._scrollbar.winfo_ismapped()) == precisa_rolar
            tela.botao_recuperar.invoke()
            assert recuperacoes == [True]

            tela.campo_senha.insert(0, "senha fictícia")
            tela.botao_entrar.invoke()
            assert len(sessoes) == 1
            sessoes[0].fechar()
            tela.destroy()
            assert "_mouse_wheel_all" not in janela.bind(evento)
    finally:
        ctk.set_widget_scaling(1.0)
        for tarefa in janela.tk.splitlist(janela.tk.call("after", "info")):
            janela.after_cancel(tarefa)
        janela.destroy()
