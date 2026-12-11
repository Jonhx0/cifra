"""Verifica a recuperação de erros nos fluxos gráficos do cofre."""

from tkinter import TclError, messagebox
from unittest.mock import Mock

import customtkinter as ctk
import pytest

from core import auth, db
from ui.detalhe_credencial import TelaDetalheCredencial
from ui.janela import Cifra
from ui.login import TelaLogin
from ui.nova_credencial import TelaNovaCredencial
from ui.painel import TelaPainel


@pytest.fixture
def cofre_aberto(tmp_path, monkeypatch):
    conexao = db.conectar(tmp_path / "cofre-ficticio.db")
    monkeypatch.setattr(db, "conectar", lambda: conexao)
    monkeypatch.setattr(messagebox, "askyesno", lambda *_: True)
    try:
        janela = Cifra()
    except TclError as erro:
        conexao.close()
        pytest.skip(f"Tk indisponível: {erro}")
    janela.withdraw()

    try:
        sessao = auth.cadastrar(conexao, "Teste", "teste@example.invalid", "ficticia", iteracoes=1000)
        credencial = db.adicionar_credencial(
            conexao, sessao.chave, sessao.id_usuario, "exemplo.invalid", "teste", "ficticia"
        )
        janela._cadastro_concluido(sessao)
        yield janela, credencial
    finally:
        for tarefa in janela.tk.splitlist(janela.tk.call("after", "info")):
            janela.tk.call("after", "cancel", tarefa)
        janela._fechar_aplicacao()


def test_voltar_do_detalhe_preserva_busca_e_atualiza_resultados(cofre_aberto):
    janela, credencial = cofre_aberto
    janela.attributes("-alpha", 0.0)
    janela.deiconify()
    janela.update()
    cofre = janela.tela_cofre
    sessao = cofre.sessao
    db.adicionar_credencial(
        janela.conexao, sessao.chave, sessao.id_usuario, "outra.invalid", "exemplo", "ficticia"
    )
    fora_da_busca = db.adicionar_credencial(
        janela.conexao, sessao.chave, sessao.id_usuario, "terceira.invalid", "outro", "ficticia"
    )

    def textos_da_lista(painel):
        janela.update_idletasks()
        return {
            label.cget("text")
            for cartao in painel.lista.winfo_children()
            for label in cartao.winfo_children()
            if isinstance(label, ctk.CTkLabel)
        }

    cofre.mostrar_painel()
    painel = cofre.tela_atual
    painel.campo_busca.insert(0, " ExEmPlo ")
    textos = textos_da_lista(painel)
    assert {"exemplo.invalid", "outra.invalid"} <= textos
    assert "terceira.invalid" not in textos

    cofre.mostrar_credencial(credencial)
    db.atualizar_credencial(
        janela.conexao, sessao.chave, fora_da_busca, "exemplo-novo.invalid", "outro", "ficticia"
    )
    db.atualizar_credencial(
        janela.conexao, sessao.chave, credencial, "renomeada.invalid", "teste", "ficticia"
    )
    cofre.tela_atual.ao_voltar()

    painel = cofre.tela_atual
    assert painel.campo_busca.get() == " ExEmPlo "
    textos = textos_da_lista(painel)
    assert {"outra.invalid", "exemplo-novo.invalid"} <= textos
    assert "renomeada.invalid" not in textos


@pytest.mark.parametrize("formulario_novo", [True, False], ids=["nova", "edicao"])
def test_nova_tentativa_hibp_limpa_aviso_de_senha_vazia(cofre_aberto, monkeypatch, formulario_novo):
    janela, credencial = cofre_aberto
    cofre = janela.tela_cofre
    if formulario_novo:
        cofre.mostrar_nova_credencial()
    else:
        cofre.mostrar_credencial(credencial)
        cofre.tela_atual.botao_editar.invoke()
        cofre.tela_atual.campo_senha.delete(0, "end")
    formulario = cofre.tela_atual
    aviso = formulario.label_erro

    iniciar = Mock(return_value=True)
    monkeypatch.setattr(formulario.consulta_hibp, "iniciar", iniciar)
    formulario.botao_hibp.invoke()
    assert "senha" in aviso.cget("text").lower()
    iniciar.assert_not_called()

    formulario.campo_senha.insert(0, "ficticia")
    formulario.botao_hibp.invoke()
    iniciar.assert_called_once()
    _, receber = iniciar.call_args.args
    receber(0, None)

    assert "Não encontrada" in formulario.label_hibp.cget("text")
    assert aviso.cget("text") == ""


def _botoes(container):
    for widget in container.winfo_children():
        if isinstance(widget, ctk.CTkButton):
            yield widget
        else:
            yield from _botoes(widget)


def test_edicao_reutiliza_formulario_com_gerador_e_preserva_credencial(cofre_aberto):
    janela, id_credencial = cofre_aberto
    cofre = janela.tela_cofre
    sessao = janela.sessao

    def abrir_edicao():
        cofre.tela_atual.botao_editar.invoke()
        formulario = cofre.tela_atual
        assert isinstance(formulario, TelaNovaCredencial)
        assert formulario.campo_site.get() == "exemplo.invalid"
        assert formulario.campo_usuario.get() == "teste"
        assert formulario.campo_senha.get() == "ficticia"
        assert formulario.campo_senha.cget("show")
        return formulario, {botao.cget("text"): botao for botao in _botoes(formulario)}

    cofre.mostrar_credencial(id_credencial)
    original = db.obter_credencial(janela.conexao, sessao.chave, id_credencial)
    formulario, controles = abrir_edicao()
    formulario.seletor_comprimento.set("24")
    controles["Gerar"].invoke()
    assert len(formulario.campo_senha.get()) == 24
    controles["Cancelar"].invoke()
    assert isinstance(cofre.tela_atual, TelaDetalheCredencial)
    assert db.obter_credencial(janela.conexao, sessao.chave, id_credencial) == original

    formulario, controles = abrir_edicao()
    formulario.seletor_comprimento.set("20")
    controles["Gerar"].invoke()
    nova_senha = formulario.campo_senha.get()
    assert len(nova_senha) == 20
    controles["Salvar alterações"].invoke()
    assert isinstance(cofre.tela_atual, TelaDetalheCredencial)
    assert db.obter_credencial(janela.conexao, sessao.chave, id_credencial)["senha"] == nova_senha
    assert janela.conexao.execute("SELECT count(*) FROM credencial").fetchone()[0] == 1


def test_edicao_mantem_acoes_disponiveis_em_janela_estreita(cofre_aberto):
    janela, id_credencial = cofre_aberto
    cofre = janela.tela_cofre
    ctk.set_widget_scaling(1.5)
    try:
        janela.geometry("800x550")
        janela.attributes("-alpha", 0.0)
        janela.deiconify()
        cofre.mostrar_credencial(id_credencial)
        cofre.tela_atual.botao_editar.invoke()
        formulario = cofre.tela_atual
        formulario._exibir_resultado_hibp(123456, "2026-11-30T18:00:00+00:00")
        janela.update()
        canvas = formulario.campo_site.master._parent_canvas
        controles = {botao.cget("text"): botao for botao in _botoes(formulario)}

        for texto in ("Mostrar", "Copiar", "Gerar", "Verificar agora", "Cancelar", "Salvar alterações"):
            botao = controles[texto]
            x = botao.winfo_rootx() - canvas.winfo_rootx()
            assert 0 <= x <= canvas.winfo_width() - botao.winfo_width(), texto
            assert botao.winfo_width() >= botao.winfo_reqwidth(), texto
        assert controles["Mostrar"].winfo_rooty() > formulario.campo_senha.winfo_rooty()
        x = formulario.label_hibp.winfo_rootx() - canvas.winfo_rootx()
        assert x + formulario.label_hibp.winfo_width() <= canvas.winfo_width()
        canvas.yview_moveto(1.0)
        janela.update()
        salvar = controles["Salvar alterações"]
        y = salvar.winfo_rooty() - canvas.winfo_rooty()
        assert 0 <= y <= canvas.winfo_height() - salvar.winfo_height()
    finally:
        ctk.set_widget_scaling(1.0)


def test_nova_credencial_mantem_salvar_visivel_na_altura_de_projecao(cofre_aberto):
    janela, _ = cofre_aberto
    janela.geometry("1120x640")
    janela.attributes("-alpha", 0.0)
    janela.deiconify()
    janela.tela_cofre.mostrar_nova_credencial()
    formulario = janela.tela_cofre.tela_atual
    botoes = {botao.cget("text"): botao for botao in _botoes(formulario)}
    botoes["Gerar"].invoke()
    janela.update()

    canvas = formulario.campo_site.master._parent_canvas
    salvar = botoes["Salvar credencial"]
    y = salvar.winfo_rooty() - canvas.winfo_rooty()
    assert 0 <= y <= canvas.winfo_height() - salvar.winfo_height()


def test_detalhe_mantem_texto_dos_botoes_com_site_longo_em_janela_estreita(cofre_aberto):
    janela, id_credencial = cofre_aberto
    cofre = janela.tela_cofre
    db.atualizar_credencial(
        janela.conexao, janela.sessao.chave, id_credencial,
        "portal-" + "exemplo-" * 20 + ".invalid", "usuario@example.invalid", "ficticia",
    )
    ctk.set_widget_scaling(1.5)
    try:
        janela.geometry("800x550")
        janela.attributes("-alpha", 0.0)
        janela.deiconify()
        cofre.mostrar_credencial(id_credencial)
        janela.update()

        tela = cofre.tela_atual
        botoes = {botao.cget("text"): botao for botao in _botoes(tela)}
        for acao in ("Copiar site", "Abrir site", "Copiar usuário", "Verificar agora"):
            botao = botoes[acao]
            rotulo = botao._text_label
            x = rotulo.winfo_rootx() - botao.winfo_rootx()
            assert 0 <= x <= botao.winfo_width() - rotulo.winfo_width(), acao
            assert rotulo.winfo_width() >= rotulo.winfo_reqwidth(), acao
    finally:
        ctk.set_widget_scaling(1.0)


@pytest.mark.parametrize("encerrar_sessao", [False, True], ids=["retorna-ao-painel", "retorna-ao-login"])
def test_aviso_de_credencial_indisponivel_respeita_a_sessao(cofre_aberto, monkeypatch, encerrar_sessao):
    janela, credencial = cofre_aberto
    cofre = janela.tela_cofre
    sessao = janela.sessao
    db.excluir_credencial(janela.conexao, credencial)

    def mostrar_aviso(*args, **kwargs):
        if encerrar_sessao:
            janela._logout()

    aviso = Mock(side_effect=mostrar_aviso)
    erros_tk = Mock()
    monkeypatch.setattr(messagebox, "showerror", aviso)
    monkeypatch.setattr(janela, "report_callback_exception", erros_tk)

    cofre.mostrar_credencial(credencial)
    janela.update_idletasks()

    aviso.assert_called_once()
    erros_tk.assert_not_called()
    if encerrar_sessao:
        assert not sessao.aberta
        tela, = janela.winfo_children()
        assert isinstance(tela, TelaLogin)
    else:
        assert sessao.aberta
        assert isinstance(cofre.tela_atual, TelaPainel)
