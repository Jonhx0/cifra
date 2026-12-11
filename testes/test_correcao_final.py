"""Regressões de concorrência, migração, integridade e clipboard."""
import concurrent.futures
import sqlite3
import threading
from contextlib import closing
from types import SimpleNamespace
from tkinter import TclError
from unittest.mock import Mock

import pytest
from customtkinter import CTkButton

from core import auth, cripto, db, hibp
from ui.clipboard import ClipboardTemporario
from ui.detalhe_credencial import TelaDetalheCredencial
from ui.janela import Cifra
from ui.painel import TelaPainel


@pytest.fixture
def vault(tmp_path):
    con = db.conectar(tmp_path / "cofre.db")
    uid, key = db.criar_usuario(con, "Teste", "teste@example.invalid", "senha-teste", iteracoes=1000)
    cid = db.adicionar_credencial(con, key, uid, "site", "usuario", "antiga")
    yield con, uid, key, cid
    con.close()


def test_dois_cadastros_so_criam_uma_conta(tmp_path, monkeypatch):
    path = tmp_path / "concorrente.db"
    db.conectar(path).close()
    barrier = threading.Barrier(2)
    original = cripto.derivar_chave

    def derivar(*args):
        barrier.wait(timeout=5)
        return original(*args)

    monkeypatch.setattr(cripto, "derivar_chave", derivar)

    def cadastrar(i):
        con = db.conectar(path)
        try:
            db.criar_usuario(con, "Teste", f"{i}@example.invalid", "senha", iteracoes=1000)
            return True
        except db.ErroDeBanco:
            return False
        finally:
            con.close()

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(cadastrar, range(2))) == [False, True]
    con = db.conectar(path)
    assert con.execute("SELECT COUNT(*) FROM usuario").fetchone()[0] == 1
    con.close()


def test_edicao_antiga_nao_substitui_senha_nova(vault):
    con, _, key, cid = vault
    antiga = db.obter_credencial(con, key, cid)
    db.atualizar_credencial(con, key, cid, "site", "usuario", "nova")
    with pytest.raises(db.ConflitoDeEdicao):
        db.atualizar_credencial(con, key, cid, "site", "outro", "antiga", blob_esperado=antiga["_blob"])
    assert db.obter_credencial(con, key, cid)["senha"] == "nova"


def test_exclusao_recusa_registro_modificado(vault):
    con, _, key, cid = vault
    antiga = db.obter_credencial(con, key, cid)
    db.atualizar_credencial(con, key, cid, "site", "u", "nova")
    with pytest.raises(db.ConflitoDeEdicao):
        db.excluir_credencial(con, cid, blob_esperado=antiga["_blob"])
    assert db.obter_credencial(con, key, cid)["senha"] == "nova"


def test_identificador_excluido_nao_e_reutilizado(vault):
    con, uid, key, cid = vault
    antiga = db.obter_credencial(con, key, cid)
    db.excluir_credencial(con, cid, blob_esperado=antiga["_blob"])
    novo = db.adicionar_credencial(con, key, uid, "outro", "u", "p")
    assert novo > cid
    with pytest.raises(db.ConflitoDeEdicao):
        db.excluir_credencial(con, cid, blob_esperado=antiga["_blob"])
    assert db.obter_credencial(con, key, novo)["site"] == "outro"


def test_hibp_nao_desfaz_edicao_entre_leitura_e_gravacao(vault, monkeypatch):
    con, _, key, cid = vault
    other = db.conectar(con.execute("PRAGMA database_list").fetchone()[2])
    original = db.obter_credencial
    antigo = original(other, key, cid)

    def ler_com_edicao(*args):
        value = original(*args)
        db.atualizar_credencial(other, key, cid, "site", "u", "nova", blob_esperado=antigo["_blob"])
        return value

    monkeypatch.setattr(db, "obter_credencial", ler_com_edicao)
    try:
        with pytest.raises(db.ConflitoDeEdicao):
            db.atualizar_estado_hibp(con, key, cid, 0, "2026-10-28T12:00:00+00:00", senha_esperada="antiga")
        assert original(con, key, cid)["senha"] == "nova"
    finally:
        other.close()


def test_hibp_recusa_versao_antiga_mesmo_com_mesma_senha(vault):
    con, _, key, cid = vault
    antiga = db.obter_credencial(con, key, cid)
    db.atualizar_credencial(con, key, cid, "site-alterado", "u", "antiga")
    with pytest.raises(db.ConflitoDeEdicao):
        db.atualizar_estado_hibp(con, key, cid, 0, "2026-10-28", blob_esperado=antiga["_blob"])


def test_registro_corrompido_preserva_lista_autenticada(vault):
    con, uid, key, good = vault
    bad = db.adicionar_credencial(con, key, uid, "ruim", "u", "p")
    con.execute("UPDATE credencial SET blob=? WHERE id=?", (b"truncado", bad))
    con.commit()
    with pytest.raises(db.CredenciaisDanificadas) as erro:
        db.listar_credenciais(con, key, uid, incluir_senha=False)
    assert erro.value.ids == [bad]
    assert [c["id"] for c in erro.value.credenciais] == [good]
    assert "senha" not in erro.value.credenciais[0]
    assert con.execute("SELECT COUNT(*) FROM credencial").fetchone()[0] == 2


@pytest.mark.parametrize("valor", [10_000_001, 2**63 - 1])
def test_iteracoes_excessivas_rejeitadas_antes_da_derivacao(vault, monkeypatch, valor):
    con, _, _, _ = vault
    con.execute("UPDATE usuario SET iteracoes=?", (valor,))
    con.commit()
    derive = Mock(side_effect=AssertionError("não deve derivar"))
    monkeypatch.setattr(cripto, "derivar_chave", derive)
    with pytest.raises(db.ErroDeBanco):
        db.abrir_vault(con, "senha-teste")
    derive.assert_not_called()


@pytest.mark.parametrize("valor", [0, -1, True, 10_000_001])
def test_kdf_rejeita_parametro_invalido(valor):
    with pytest.raises(ValueError):
        cripto.derivar_chave("s", b"x" * 16, valor)


@pytest.mark.parametrize("primeira,segunda", [(12, 0), (0, 12), (0, 0)])
def test_hibp_rejeita_sufixo_duplicado(primeira, segunda):
    suffix = "A" * 35
    with pytest.raises(hibp.ErroHIBP):
        hibp._buscar_sufixo(f"{suffix}:{primeira}\n{suffix}:{segunda}", suffix)


def banco_antigo(path, duas_contas=False):
    con = sqlite3.connect(path)
    con.executescript(db.SCHEMA.replace(" AUTOINCREMENT", ""))
    salt = cripto.gerar_salt()
    key = cripto.derivar_chave("antiga", salt, 1000)
    verificador = cripto.cifrar(key, db.FRASE_VERIFICACAO, db.AAD_VERIFICADOR)
    con.execute("INSERT INTO usuario VALUES (7, 'Teste', 't@example.invalid', ?, 1000, ?)", (salt, verificador))
    if duas_contas:
        con.execute("INSERT INTO usuario VALUES (8, 'Outro', 'o@example.invalid', ?, 1000, ?)", (salt, verificador))
    blob = cripto.cifrar(key, db._empacotar("site", "u", "p"), db._aad(42))
    con.execute("INSERT INTO credencial VALUES (42,7,?)", (blob,))
    con.commit()
    con.close()
    return key, blob


def test_migracao_preserva_ids_blobs_e_login(tmp_path):
    path = tmp_path / "legado.db"
    key, blob = banco_antigo(path)
    con = db.conectar(path)
    assert db.abrir_vault(con, "antiga") == (7, key)
    assert db.obter_credencial(con, key, 42)["_blob"] == blob
    db.excluir_credencial(con, 42)
    assert db.adicionar_credencial(con, key, 7, "novo", "u", "p") == 43
    assert con.execute("PRAGMA foreign_key_check").fetchall() == []
    con.close()
    con = db.conectar(path)
    assert db.obter_credencial(con, key, 43)["site"] == "novo"
    con.close()


def test_banco_com_duas_contas_e_recusado_sem_apagar_dados(tmp_path):
    path = tmp_path / "inconsistente.db"
    banco_antigo(path, duas_contas=True)
    with pytest.raises(db.ErroDeBanco, match="mais de uma conta"):
        db.conectar(path)
    con = sqlite3.connect(path)
    assert con.execute("SELECT COUNT(*) FROM usuario").fetchone()[0] == 2
    assert con.execute("SELECT id FROM credencial").fetchone()[0] == 42
    assert con.execute("PRAGMA user_version").fetchone()[0] == 0
    con.close()


@pytest.fixture
def clipboard_falso(monkeypatch):
    monkeypatch.setattr("ui.clipboard._WINDOWS", False)
    state = {"text": "", "pending": {}, "serial": 0, "fail_read": False, "fail_clear": False}
    state.update(read_attempts=0, delay_ms=None)

    def after(ms, callback):
        state["serial"] += 1
        state["delay_ms"] = ms
        token = state["serial"]
        state["pending"][token] = callback
        return token

    def clear():
        if state["fail_clear"]:
            raise TclError("ocupado")
        state["text"] = ""

    def read():
        state["read_attempts"] += 1
        if state["fail_read"]:
            raise TclError("ocupado")
        return state["text"]

    window = SimpleNamespace(after=after, after_cancel=lambda t: state["pending"].pop(t, None),
                             clipboard_get=read, clipboard_clear=clear,
                             clipboard_append=lambda s: state.update(text=s))
    aviso = Mock()
    return state, ClipboardTemporario(window, aviso), aviso


@pytest.mark.parametrize("failure", ["fail_read", "fail_clear"])
def test_clipboard_repete_falha_e_limpa_depois(failure, clipboard_falso):
    state, controle, aviso = clipboard_falso
    assert controle.copiar("segredo")
    state[failure] = True
    assert not controle.limpar()
    assert controle.hash is not None and len(state["pending"]) == 1
    state[failure] = False
    state["pending"][controle.timer]()
    assert state["text"] == "" and controle.hash is None
    assert not state["pending"]
    aviso.assert_not_called()


def test_clipboard_para_repeticao_e_avisa_no_limite(clipboard_falso):
    state, controle, aviso = clipboard_falso
    controle.copiar("segredo")
    state["fail_read"] = True
    for _ in range(15):
        controle.limpar()
    assert not state["pending"]
    aviso.assert_called_once()
    assert controle.hash is not None
    state["fail_read"] = False
    assert controle.encerrar()
    assert state["text"] == ""


def test_clipboard_fechamento_nao_deixa_timer_pendente(clipboard_falso):
    state, controle, _ = clipboard_falso
    controle.copiar("segredo")
    state["fail_clear"] = True
    assert not controle.encerrar()
    assert not state["pending"]


def test_clipboard_nova_copia_cancela_prazo_antigo(clipboard_falso):
    state, controle, _ = clipboard_falso
    controle.copiar("primeira")
    timer = controle.timer
    controle.copiar("segunda")
    assert timer not in state["pending"]
    assert len(state["pending"]) == 1
    state["text"] = "texto externo"
    assert controle.limpar()
    assert state["text"] == "texto externo"


@pytest.mark.parametrize("bloqueio,repeticao_agendada", [("manual", False), ("inatividade", False), ("manual", True)])
def test_bloqueio_preserva_intervalo_da_limpeza_do_clipboard(
    bloqueio, repeticao_agendada, tmp_path, monkeypatch, clipboard_falso
):
    conexao = db.conectar(tmp_path / "cofre.db")
    monkeypatch.setattr(db, "conectar", lambda: conexao)
    if bloqueio == "inatividade":
        monkeypatch.setattr("ui.cofre.SEGUNDOS_INATIVIDADE", 0)

    try:
        janela = Cifra()
    except TclError as erro:
        conexao.close()
        pytest.skip(f"Tk indisponível: {erro}")

    janela.withdraw()
    state, controle, aviso = clipboard_falso
    janela.clipboard_sensivel = controle
    try:
        sessao = auth.cadastrar(conexao, "Teste", "teste@example.invalid", "mestra", iteracoes=1000)
        janela._cadastro_concluido(sessao)
        cofre = janela.tela_cofre
        assert cofre.copiar_senha_temporariamente("senha fictícia")
        state["fail_read"] = True
        prazo_anterior = None
        if repeticao_agendada:
            tentativa, = state["pending"].values()
            tentativa()
            prazo_anterior, = state["pending"]

        if bloqueio == "inatividade":
            janela.update()
        else:
            botao, = (
                widget
                for grupo in cofre.sidebar.winfo_children()
                for widget in grupo.winfo_children()
                if isinstance(widget, CTkButton) and widget.cget("text") == "Bloquear vault"
            )
            botao.invoke()

        assert not sessao.aberta
        assert janela.tela_cofre is None
        assert state["read_attempts"] == 1
        prazo, = state["pending"]
        assert state["delay_ms"] == 1000
        if prazo_anterior is not None:
            assert prazo == prazo_anterior

        state["fail_read"] = False
        state["pending"][prazo]()
        assert state["text"] == ""
        assert not state["pending"]
        aviso.assert_not_called()
    finally:
        state["fail_read"] = False
        for tarefa in janela.tk.splitlist(janela.tk.call("after", "info")):
            janela.after_cancel(tarefa)
        janela._fechar_aplicacao()


def test_interface_exclusao_envia_versao_lida(vault, monkeypatch):
    con, _, key, cid = vault
    antiga = db.obter_credencial(con, key, cid)
    db.atualizar_credencial(con, key, cid, "novo", "u", "nova")
    tela = SimpleNamespace(sessao=SimpleNamespace(aberta=True, conexao=con),
                           credencial_original=antiga, id_credencial=cid,
                           winfo_exists=lambda: True, ao_voltar=Mock(), ao_feedback=Mock())
    monkeypatch.setattr("ui.detalhe_credencial.messagebox.askyesno", lambda *a: True)
    erro = Mock()
    monkeypatch.setattr("ui.detalhe_credencial.messagebox.showerror", erro)
    TelaDetalheCredencial._excluir(tela)
    erro.assert_called_once()
    tela.ao_voltar.assert_not_called()
    assert db.obter_credencial(con, key, cid)["senha"] == "nova"


def test_painel_distingue_falha_global_de_cofre_vazio(monkeypatch):
    tela = SimpleNamespace(sessao=SimpleNamespace(conexao=None, chave=b"", id_usuario=1),
                           label_integridade=Mock(), label_total=Mock(),
                           label_nao_encontradas=Mock(), label_vazadas=Mock(),
                           label_nao_verificadas=Mock(), _mostrar_credenciais=Mock())
    monkeypatch.setattr(db, "listar_credenciais", Mock(side_effect=db.ErroDeBanco("falha")))
    TelaPainel.atualizar_lista(tela)
    assert tela._erro_listagem
    assert tela.label_total.configure.call_args.kwargs["text"] == "Leitura indisponível"
    assert tela.label_nao_verificadas.configure.call_args.kwargs["text"] == "—"


@pytest.mark.parametrize(
    "edicao",
    [("site", "usuario", "nova"), ("site-novo", "usuario-novo", "nova"), None],
    ids=["senha-alterada", "campos-alterados", "credencial-excluida"],
)
def test_copia_do_painel_recusa_versao_desatualizada(vault, monkeypatch, edicao):
    con, uid, key, cid = vault
    tela = Mock(sessao=SimpleNamespace(conexao=con, id_usuario=uid, chave=key))
    aviso = Mock()
    monkeypatch.setattr("ui.painel.messagebox.showwarning", aviso)
    TelaPainel.atualizar_lista(tela)
    exibida = tela.credenciais[0]
    assert "senha" not in exibida

    TelaPainel._copiar_senha_credencial(tela, exibida["id"], exibida["_blob"])
    tela.ao_copiar_senha.assert_called_once_with("antiga")
    tela.ao_copiar_senha.reset_mock()

    caminho = con.execute("PRAGMA database_list").fetchone()[2]
    with closing(db.conectar(caminho)) as outra_instancia:
        if edicao is None:
            db.excluir_credencial(outra_instancia, cid)
        else:
            db.atualizar_credencial(outra_instancia, key, cid, *edicao)

    TelaPainel._copiar_senha_credencial(tela, exibida["id"], exibida["_blob"])
    aviso.assert_called_once()
    tela.ao_copiar_senha.assert_not_called()

    TelaPainel.atualizar_lista(tela)
    if edicao is None:
        assert not tela.credenciais
    else:
        atual = tela.credenciais[0]
        TelaPainel._copiar_senha_credencial(tela, atual["id"], atual["_blob"])
        tela.ao_copiar_senha.assert_called_once_with("nova")
