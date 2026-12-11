"""Verifica as mensagens da busca do painel com SQLite e widgets reais."""

from contextlib import closing
from tkinter import TclError

import customtkinter as ctk
import pytest

from core import auth, db
from ui.painel import TelaPainel


def test_busca_distingue_filtro_vazio_de_estados_de_leitura(tmp_path):
    try:
        janela = ctk.CTk()
    except TclError as erro:
        pytest.skip(f"Tk indisponível: {erro}")
    janela.withdraw()

    def mensagem_da_lista():
        (rotulo,) = painel.lista.winfo_children()
        return rotulo.cget("text")

    try:
        with closing(db.conectar(tmp_path / "cofre.db")) as conexao:
            sessao = auth.cadastrar(conexao, "Teste", "teste@example.invalid", "ficticia", iteracoes=1000)
            integra = db.adicionar_credencial(
                conexao, sessao.chave, sessao.id_usuario, "exemplo.invalid", "teste", "ficticia"
            )
            danificada = db.adicionar_credencial(
                conexao, sessao.chave, sessao.id_usuario, "outro.invalid", "teste", "ficticia"
            )
            with conexao:
                conexao.execute("UPDATE credencial SET blob = ? WHERE id = ?", (b"", danificada))
            painel = TelaPainel(janela, sessao, None, None, None)

            aviso = painel.label_integridade.cget("text")
            assert "1 registro(s) não puderam ser lidos" in aviso
            painel.campo_busca.insert(0, "termo sem correspondência")
            assert mensagem_da_lista() == "Nenhuma credencial corresponde à busca."
            assert painel.label_integridade.cget("text") == aviso

            painel.campo_busca.delete(0, "end")
            painel.campo_busca.insert(0, "EXEMPLO")
            (linha,) = painel.lista.winfo_children()
            assert any(
                isinstance(widget, ctk.CTkLabel) and widget.cget("text") == "exemplo.invalid"
                for widget in linha.winfo_children()
            )

            with conexao:
                conexao.execute("UPDATE credencial SET blob = ? WHERE id = ?", (b"", integra))
            painel.atualizar_lista()
            assert mensagem_da_lista() == "Nenhuma credencial legível."
            assert "2 registro(s) não puderam ser lidos" in painel.label_integridade.cget("text")

            db.excluir_credencial(conexao, integra)
            db.excluir_credencial(conexao, danificada)
            painel.campo_busca.delete(0, "end")
            painel.atualizar_lista()
            assert mensagem_da_lista() == "Nenhuma credencial cadastrada."
            assert not painel.label_integridade.cget("text")

        painel.atualizar_lista()
        assert mensagem_da_lista() == "Não foi possível ler as credenciais."
        assert painel.label_total.cget("text") == "Leitura indisponível"
    finally:
        for tarefa in janela.tk.splitlist(janela.tk.call("after", "info")):
            janela.after_cancel(tarefa)
        janela.destroy()
