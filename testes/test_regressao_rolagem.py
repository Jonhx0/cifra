"""Verifica a rolagem e a liberação dos formulários com Tk real."""

import gc
import weakref
from contextlib import closing
from tkinter import TclError

import customtkinter as ctk
import pytest

from core import auth, db, hibp
from ui.cadastro import TelaCadastro
from ui.janela import Cifra
from ui.quadro_rolavel import QuadroRolavel


@pytest.fixture
def janela():
    try:
        raiz = ctk.CTk()
    except TclError as erro:
        pytest.skip(f"Tk indisponível: {erro}")
    yield raiz
    for tarefa in raiz.tk.splitlist(raiz.tk.call("after", "info")):
        raiz.after_cancel(tarefa)
    raiz.destroy()


def test_roda_em_widget_filho_e_destruicao_preserva_outros_eventos(janela):
    janela.geometry("320x200")
    sistema = janela.tk.call("tk", "windowingsystem")
    evento = "<Button-5>" if sistema == "x11" else "<MouseWheel>"
    parametros = {} if sistema == "x11" else {"delta": -120}
    notificacoes = []
    externo = janela.bind(evento, lambda _: notificacoes.append(True))
    quadro = QuadroRolavel(janela)
    quadro.pack(fill="both", expand=True)
    for indice in range(30):
        rotulo = ctk.CTkLabel(quadro, text=f"Linha {indice}")
        rotulo.pack()
        if indice == 0:
            primeiro = rotulo

    janela.update()
    primeiro.event_generate(evento, **parametros)
    assert quadro._parent_canvas.yview()[0] > 0
    assert notificacoes == [True]

    quadro.destroy()
    assert externo in janela.bind(evento)
    assert "_mouse_wheel_all" not in janela.bind(evento)


@pytest.mark.parametrize("escala", [1.0, 1.5])
def test_cadastro_em_janela_minima_alcanca_botao_e_cria_conta(janela, tmp_path, escala):
    ctk.set_widget_scaling(escala)
    janela.geometry("800x550")
    sistema = janela.tk.call("tk", "windowingsystem")
    evento = "<Button-5>" if sistema == "x11" else "<MouseWheel>"
    parametros = {} if sistema == "x11" else {"delta": -120}
    sessoes = []

    try:
        with closing(db.conectar(tmp_path / "cadastro.db")) as conexao:
            tela = TelaCadastro(janela, conexao, sessoes.append)
            tela.pack(fill="both", expand=True)
            tela.campo_senha.insert(0, "fraca")
            janela.update()
            area = tela._area_formulario
            canvas = area._parent_canvas
            cartao = tela.campo_nome.master
            botao = next(filho for filho in cartao.winfo_children() if isinstance(filho, ctk.CTkButton))
            assert area._scrollbar.winfo_ismapped()
            assert tela.label_dica.cget("text")

            for _ in range(30):
                tela.campo_senha.event_generate(evento, **parametros)
            janela.update()
            x = botao.winfo_rootx() - canvas.winfo_rootx()
            y = botao.winfo_rooty() - canvas.winfo_rooty()
            assert 0 <= x <= canvas.winfo_width() - botao.winfo_width()
            assert 0 <= y <= canvas.winfo_height() - botao.winfo_height()

            botao.invoke()
            assert tela.label_erro.cget("text") == "Informe o nome."
            tela.campo_nome.insert(0, "Conta de teste")
            tela.campo_email.insert(0, "cadastro@example.invalid")
            tela.campo_confirmacao.insert(0, "fraca")
            botao.invoke()
            assert db.existe_usuario(conexao)
            assert len(sessoes) == 1
            sessoes[0].fechar()

            valor_senha = tela.valor_senha
            tela.destroy()
            assert valor_senha.get() == ""
            assert "_mouse_wheel_all" not in janela.bind(evento)
    finally:
        ctk.set_widget_scaling(1.0)


def test_sair_do_formulario_libera_senha_e_callbacks(tmp_path, monkeypatch):
    conexao = db.conectar(tmp_path / "cofre.db")
    monkeypatch.setattr(db, "conectar", lambda: conexao)
    try:
        janela = Cifra()
    except TclError as erro:
        conexao.close()
        pytest.skip(f"Tk indisponível: {erro}")
    janela.withdraw()
    monkeypatch.setattr("tkinter.messagebox.askyesno", lambda *_: True)
    monkeypatch.setattr(hibp, "verificar_hash", lambda _: 0)

    try:
        sessao = auth.cadastrar(conexao, "Teste", "teste@example.invalid", "mestra", iteracoes=1000)
        credencial = db.adicionar_credencial(conexao, sessao.chave, sessao.id_usuario, "site", "usuario", "ficticia")
        janela._cadastro_concluido(sessao)
        cofre = janela.tela_cofre
        evento = "<Button-5>" if janela.tk.call("tk", "windowingsystem") == "x11" else "<MouseWheel>"
        quantidade_inicial = janela.bind(evento).count("_mouse_wheel_all")
        formularios = []

        for abrir in (cofre.mostrar_nova_credencial, lambda: cofre.mostrar_credencial(credencial)) * 3:
            abrir()
            formulario = cofre.tela_atual
            if not formulario.campo_senha.get():
                formulario.campo_senha.insert(0, "senha de teste")
            senha_tcl = formulario.valor_senha
            formulario._verificar_hibp()
            assert formulario.consulta_hibp.ativa
            formularios.append(weakref.ref(formulario))

            cofre.mostrar_painel()
            assert senha_tcl.get() == ""
            assert not formulario.consulta_hibp.ativa
            assert janela.bind(evento).count("_mouse_wheel_all") == quantidade_inicial
            del formulario

        janela._logout()
        gc.collect()
        assert all(formulario() is None for formulario in formularios)
        assert janela.bind(evento).count("_mouse_wheel_all") == 1  # A tela de login tem sua própria área rolável.
        assert "_mouse_wheel_all" not in janela.bind_all(evento)
    finally:
        janela._fechar_aplicacao()
