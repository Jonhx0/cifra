"""Ensaios de rolagem, busca e ações do painel com Tk e SQLite reais."""

from contextlib import closing
from math import ceil
from tkinter import TclError

import customtkinter as ctk
import pytest

from core import auth, db
from ui.painel import TelaPainel

TOTAL = 200
ULTIMO_SITE = "site-200.exemplo.invalid"
ULTIMO_USUARIO = "ultimo-usuario"


@pytest.fixture
def painel_com_credenciais(tmp_path):
    try:
        janela = ctk.CTk()
    except TclError as erro:
        pytest.skip(f"Tk indisponível: {erro}")

    janela.attributes("-alpha", 0)
    janela.geometry("1000x560")
    caminho = tmp_path / "cofre.db"
    visualizados = []
    senhas_copiadas = []
    try:
        with closing(db.conectar(caminho)) as conexao:
            sessao = auth.cadastrar(conexao, "Teste", "teste@example.invalid", "ficticia", iteracoes=1000)
            for numero in range(1, TOTAL + 1):
                ultimo_id = db.adicionar_credencial(
                    conexao,
                    sessao.chave,
                    sessao.id_usuario,
                    f"site-{numero:03}.exemplo.invalid",
                    ULTIMO_USUARIO if numero == TOTAL else "usuario-comum",
                    f"senha-ficticia-{numero:03}",
                )

            painel = TelaPainel(janela, sessao, None, visualizados.append, senhas_copiadas.append)
            painel.pack(fill="both", expand=True)
            janela.update()
            try:
                yield janela, painel, caminho, ultimo_id, visualizados, senhas_copiadas
            finally:
                painel.destroy()
                sessao.fechar()
    finally:
        for tarefa in janela.tk.splitlist(janela.tk.call("after", "info")):
            janela.after_cancel(tarefa)
        janela.destroy()


def _linhas_por_site(painel):
    return {
        rotulo.cget("text"): linha
        for linha in painel.lista.winfo_children()
        if isinstance(linha, ctk.CTkFrame)
        for rotulo in linha.winfo_children()
        if isinstance(rotulo, ctk.CTkLabel) and rotulo.cget("text").endswith(".exemplo.invalid")
    }


def _verificar_montagem_limitada(painel, canvas):
    linhas = _linhas_por_site(painel)
    assert linhas
    assert all(linha.winfo_ismapped() for linha in linhas.values())
    altura_linha = min(linha.winfo_height() for linha in linhas.values())
    # O limite admite linhas parciais nas bordas e uma pequena margem de rolagem.
    assert len(linhas) <= ceil(canvas.winfo_height() / altura_linha) + 4
    return linhas


def test_montagem_acompanha_rolagem_e_redimensionamento(painel_com_credenciais):
    janela, painel, _, ultimo_id, visualizados, _ = painel_com_credenciais
    canvas = painel.lista._parent_canvas

    inicio = _verificar_montagem_limitada(painel, canvas)
    assert f"{TOTAL} credenciais" == painel.label_total.cget("text")
    assert "site-001.exemplo.invalid" in inicio
    assert ULTIMO_SITE not in inicio

    canvas.yview_moveto(0.5)
    janela.update()
    meio = _verificar_montagem_limitada(painel, canvas)
    assert not inicio.keys() & meio.keys()
    assert any(98 <= int(site[5:8]) <= 105 for site in meio)

    canvas.yview_moveto(1)
    janela.update()
    fim = _verificar_montagem_limitada(painel, canvas)
    assert not meio.keys() & fim.keys()
    ultima = fim[ULTIMO_SITE]
    assert canvas.yview()[1] == 1.0
    assert canvas.winfo_rooty() <= ultima.winfo_rooty()
    assert ultima.winfo_rooty() + ultima.winfo_height() <= canvas.winfo_rooty() + canvas.winfo_height()
    visualizar = next(
        widget for widget in ultima.winfo_children()
        if isinstance(widget, ctk.CTkButton) and widget.cget("text") == "Visualizar"
    )
    visualizar.invoke()
    assert visualizados == [ultimo_id]

    janela.geometry("1000x820")
    janela.update()
    canvas.yview_moveto(1)
    janela.update()
    ampliada = _verificar_montagem_limitada(painel, canvas)
    assert fim.keys() < ampliada.keys()
    assert canvas.yview()[1] == 1.0

    janela.geometry("1000x560")
    janela.update()
    canvas.yview_moveto(0)
    janela.update()
    assert _verificar_montagem_limitada(painel, canvas).keys() == inicio.keys()


def test_busca_usuario_fora_da_area_e_acoes_da_versao_exibida(painel_com_credenciais, monkeypatch):
    janela, painel, caminho, ultimo_id, visualizados, senhas_copiadas = painel_com_credenciais
    canvas = painel.lista._parent_canvas
    canvas.yview_moveto(0.5)
    janela.update()

    painel.campo_busca.insert(0, ULTIMO_USUARIO.upper())
    janela.update()
    linhas = _linhas_por_site(painel)
    assert linhas.keys() == {ULTIMO_SITE}
    assert canvas.yview() == (0.0, 1.0)

    botoes = {
        widget.cget("text"): widget
        for widget in linhas[ULTIMO_SITE].winfo_children()
        if isinstance(widget, ctk.CTkButton)
    }
    botoes["Visualizar"].invoke()
    botoes["Copiar"].invoke()
    assert visualizados == [ultimo_id]
    assert senhas_copiadas == ["senha-ficticia-200"]

    avisos = []
    monkeypatch.setattr("ui.painel.messagebox.showwarning", lambda titulo, _texto: avisos.append(titulo))
    with closing(db.conectar(caminho)) as outra_conexao:
        db.atualizar_credencial(
            outra_conexao, painel.sessao.chave, ultimo_id, ULTIMO_SITE, ULTIMO_USUARIO, "senha-ficticia-nova"
        )
    botoes["Copiar"].invoke()
    assert avisos == ["Credencial desatualizada"]
    assert senhas_copiadas == ["senha-ficticia-200"]
