"""Exercita a recuperação do formulário quando outra instância cria a conta."""

from contextlib import closing
from tkinter import TclError, messagebox

import pytest

from core import cripto, db
from ui.cadastro import TelaCadastro
from ui.janela import Cifra
from ui.login import TelaLogin


@pytest.mark.parametrize("durante_derivacao", [False, True], ids=["ja-cadastrada", "durante-derivacao"])
def test_cadastro_concorrente_abre_login_sem_autenticar(tmp_path, monkeypatch, durante_derivacao):
    banco = tmp_path / "cofre-ficticio.db"
    referencia = tmp_path / "referencia-ficticia.sqlite3"
    conectar = db.conectar

    def abrir_cofre():
        return conectar(banco, caminho_estado=referencia)

    monkeypatch.setattr(db, "conectar", abrir_cofre)
    monkeypatch.setattr(cripto, "ITERACOES", 1000)
    avisos = []
    monkeypatch.setattr(messagebox, "showerror", lambda *aviso: avisos.append(aviso))
    try:
        janela = Cifra()
    except TclError as erro:
        pytest.skip(f"Tk indisponível: {erro}")
    janela.withdraw()

    try:
        cadastro, = janela.winfo_children()
        assert isinstance(cadastro, TelaCadastro)
        cadastro.campo_nome.insert(0, "Segunda conta")
        cadastro.campo_email.insert(0, "segunda@example.invalid")
        cadastro.campo_senha.insert(0, "ficticia-segunda")
        cadastro.campo_confirmacao.insert(0, "ficticia-segunda")
        valor_senha = cadastro.valor_senha

        with closing(abrir_cofre()) as outra:
            def cadastrar_primeira_conta():
                db.criar_usuario(outra, "Primeira conta", "primeira@example.invalid", "ficticia-primeira")

            if durante_derivacao:
                derivar = cripto.derivar_chave

                def derivar_com_cadastro_concorrente(senha, salt, iteracoes):
                    if senha == "ficticia-segunda":
                        cadastrar_primeira_conta()
                    return derivar(senha, salt, iteracoes)

                monkeypatch.setattr(cripto, "derivar_chave", derivar_com_cadastro_concorrente)
            else:
                cadastrar_primeira_conta()

            cadastro._cadastrar()

        assert len(avisos) == 1
        login, = janela.winfo_children()
        assert isinstance(login, TelaLogin)
        assert login.usuario["email"] == "primeira@example.invalid"
        assert janela.sessao is None
        assert valor_senha.get() == ""
    finally:
        for tarefa in janela.tk.splitlist(janela.tk.call("after", "info")):
            janela.tk.call("after", "cancel", tarefa)
        janela._fechar_aplicacao()
