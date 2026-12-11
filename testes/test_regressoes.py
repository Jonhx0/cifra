"""Reproduz erros de dados inválidos e verifica que as correções os tratam."""

import json
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from core import cripto, db, gerador, hibp
from ui.detalhe_credencial import TelaDetalheCredencial
from ui.nova_credencial import TelaNovaCredencial
from ui.cofre import TelaCofre
from ui.login import TelaLogin


@pytest.mark.parametrize("blob", [b"", b"curto", b"x" * 12, b"x" * 27, "texto", None])
def test_blob_truncado_gera_erro_tratavel(blob):
    """Dados incompletos usam o mesmo erro que a interface já sabe exibir."""
    with pytest.raises(cripto.FalhaDeAutenticacao):
        cripto.decifrar(bytes(32), blob, b"1")


@pytest.mark.parametrize("resposta", ["", " \n", "<html>erro</html>", "A" * 35 + ":-2", "A" * 35 + ":1\ninvalida"])
def test_resposta_hibp_invalida_nao_vira_senha_nao_encontrada(resposta):
    """Uma resposta quebrada nunca é apresentada como ausência de vazamentos."""
    with pytest.raises(hibp.ErroHIBP):
        hibp._buscar_sufixo(resposta, "B" * 35)


def test_padding_hibp_com_zero_e_aceito():
    """Linhas válidas com zero continuam compatíveis com o padding da API."""
    assert hibp._buscar_sufixo("A" * 35 + ":0\r\n", "A" * 35) == 0


@pytest.mark.parametrize("comprimento", [12.5, True, "16", None])
def test_gerador_recusa_comprimento_nao_inteiro(comprimento):
    """Evita arredondamento silencioso e tipos que quebrariam a geração."""
    with pytest.raises(ValueError):
        gerador.gerar_senha(comprimento)


@pytest.fixture
def cofre(tmp_path):
    """Cria um banco descartável sem abrir o banco pessoal do projeto."""
    con = db.conectar(tmp_path / "regressao.db")
    uid, chave = db.criar_usuario(con, "Teste", "t@exemplo.com", "mestra", iteracoes=1000)
    cid = db.adicionar_credencial(con, chave, uid, "site.com", "u", "antiga")
    yield con, uid, chave, cid
    con.close()


@pytest.mark.parametrize("campo,valor", [("site", 7), ("usuario", []), ("senha", None), ("hibp_ocorrencias", -1), ("hibp_ocorrencias", True), ("modificado_em", 23), ("modificado_em", "data quebrada"), ("hibp_ocorrencias", 0)])
def test_credencial_com_campos_invalidos_nao_quebra_interface(cofre, campo, valor):
    """Um conteúdo cifrado com formato inválido é recusado antes de chegar à tela."""
    con, uid, chave, cid = cofre
    dados = {"site": "site", "usuario": "u", "senha": "s"}
    dados[campo] = valor
    blob = cripto.cifrar(chave, json.dumps(dados).encode(), str(cid).encode())
    with con:
        con.execute("UPDATE credencial SET blob=? WHERE id=?", (blob, cid))
    with pytest.raises(db.ErroDeBanco):
        db.listar_credenciais(con, chave, uid)


def test_hibp_recusa_resultado_da_senha_anterior(cofre):
    """Uma edição durante a consulta não recebe o resultado da senha antiga."""
    con, _, chave, cid = cofre
    db.atualizar_credencial(con, chave, cid, "site", "u", "nova")
    with pytest.raises(db.ErroDeBanco):
        db.atualizar_estado_hibp(con, chave, cid, 0, "2026-09-28T18:00:00+00:00", senha_esperada="antiga")
    assert db.obter_credencial(con, chave, cid)["hibp_ocorrencias"] is None


@pytest.mark.parametrize("campo,valor", [("salt", "texto"), ("salt", b"curto"), ("iteracoes", 0), ("iteracoes", -2), ("iteracoes", "invalido")])
def test_login_com_metadados_corrompidos_tem_erro_tratavel(cofre, campo, valor):
    """Um cadastro danificado não deixa exceções do derivador escapar para a tela."""
    con, _, _, _ = cofre
    with con:
        con.execute(f"UPDATE usuario SET {campo}=?", (valor,))
    with pytest.raises(db.ErroDeBanco):
        db.abrir_vault(con, "mestra")


def test_login_exige_conteudo_correto_do_verificador(cofre):
    """Não basta decifrar qualquer conteúdo para aprovar o login."""
    con, _, chave, _ = cofre
    with con:
        con.execute("UPDATE usuario SET verificador=?", (cripto.cifrar(chave, b"outra frase", db.AAD_VERIFICADOR),))
    with pytest.raises(cripto.FalhaDeAutenticacao):
        db.abrir_vault(con, "mestra")


@pytest.mark.parametrize("classe", [TelaNovaCredencial, TelaDetalheCredencial])
def test_tela_descarta_hibp_se_senha_mudou(classe):
    """O retorno assíncrono não altera o indicador referente a outra senha."""
    tela = SimpleNamespace(botao_hibp=Mock(), sessao=SimpleNamespace(aberta=True), campo_senha=Mock(), label_hibp=Mock())
    tela.campo_senha.get.return_value = "nova"
    classe._receber_hibp(tela, "antiga", 0, None)
    tela.label_hibp.configure.assert_not_called()


@pytest.mark.parametrize("site", ["https://[", "https://exemplo.com:porta", "https://com espaco.com", "javascript://alert"])
def test_abrir_site_invalido_nao_lanca_excecao(site):
    """Endereços malformados viram uma mensagem no formulário."""
    tela = SimpleNamespace(campo_site=Mock(), _mensagem=Mock())
    tela.campo_site.get.return_value = site
    TelaDetalheCredencial._abrir_site(tela)
    tela._mensagem.assert_called_once_with("Informe um endereço de site válido.")


def test_dialogo_nao_navega_depois_do_bloqueio():
    """Se a sessão fechar durante a confirmação, a tela antiga não é reutilizada."""
    tela = SimpleNamespace(tela_atual=SimpleNamespace(confirmar_saida=lambda: True), winfo_exists=lambda: False, sessao=SimpleNamespace(aberta=False))
    assert TelaCofre._pode_trocar_tela(tela) is False


def test_contagem_de_login_usa_tempo_real():
    """Depois de uma pausa no computador, o contador respeita o bloqueio expirado."""
    tela = SimpleNamespace(controle=SimpleNamespace(segundos_restantes=lambda: 0), label_mensagem=Mock(), botao_entrar=Mock(), campo_senha=Mock(), after=Mock())
    TelaLogin._atualizar_contagem(tela, 29)
    tela.botao_entrar.configure.assert_called_once_with(state="normal")
    tela.after.assert_not_called()


@pytest.mark.parametrize("classe,campos,timers", [
    (TelaLogin, {"_bloqueio_after_id": "login"}, ["login"]),
    (TelaNovaCredencial, {"_trace_id": "trace", "valor_senha": Mock(), "consulta_hibp": Mock()}, []),
    (TelaDetalheCredencial, {"valor_senha": Mock(), "consulta_hibp": Mock(), "_retorno_after_id": "voltar"}, ["voltar"]),
    (TelaCofre, {"_aviso_after_id": "aviso", "_inatividade_after_id": "inativo", "_bindings_atividade": [], "_limpar_clipboard_sensivel": Mock(), "winfo_toplevel": Mock()}, ["aviso", "inativo"]),
])
def test_destruir_tela_cancela_tarefas(monkeypatch, classe, campos, timers):
    """Fechar uma tela cancela tarefas que tentariam acessar widgets destruídos."""
    import customtkinter as ctk
    monkeypatch.setattr(ctk.CTkFrame, "destroy", lambda self: None)
    tela = object.__new__(classe)
    tela.__dict__.update(campos)
    tela.after_cancel = Mock()
    classe.destroy(tela)
    assert [c.args[0] for c in tela.after_cancel.call_args_list] == timers
    if "consulta_hibp" in campos:
        tela.consulta_hibp.cancelar.assert_called_once()
        tela.valor_senha.set.assert_called_once_with("")
    if "_trace_id" in campos:
        tela.valor_senha.trace_remove.assert_called_once_with("write", "trace")


@pytest.mark.parametrize("atual,deve_limpar", [("segredo", True), ("texto de outro programa", False)])
def test_limpeza_clipboard_preserva_copia_de_outro_programa(atual, deve_limpar, monkeypatch):
    """O vencimento da senha copiada não apaga um novo texto copiado pelo usuário."""
    from ui.clipboard import ClipboardTemporario
    monkeypatch.setattr("ui.clipboard._WINDOWS", False)
    janela = SimpleNamespace(clipboard_get=lambda: atual, clipboard_clear=Mock(), after_cancel=Mock())
    controle = ClipboardTemporario(janela)
    controle.hash = controle._hash("segredo")
    controle.timer = "copia"
    controle.limpar()
    assert janela.clipboard_clear.called is deve_limpar
    assert controle.hash is None


@pytest.mark.parametrize("classe,senha,resultado_salvo", [
    (TelaDetalheCredencial, "antiga", 7),
    (TelaNovaCredencial, "antiga", 7),
    (TelaNovaCredencial, "nova", None),
])
def test_retorno_hibp_so_persiste_senha_ja_salva(cofre, classe, senha, resultado_salvo):
    """A senha salva recebe a consulta; a senha ainda em edição guarda o resultado em memória."""
    con, _, chave, cid = cofre
    tela = SimpleNamespace(
        sessao=SimpleNamespace(aberta=True, conexao=con, chave=chave),
        campo_senha=SimpleNamespace(get=lambda: senha),
        botao_hibp=Mock(), label_hibp=Mock(), id_credencial=cid,
        credencial_original=db.obter_credencial(con, chave, cid),
        _agora_utc=lambda: "2026-09-28T18:00:00+00:00",
        _mensagem=Mock(), _atualizar_label_hibp=Mock(), _erro=Mock(), _exibir_resultado_hibp=Mock(),
    )
    classe._receber_hibp(tela, senha, 7, None)
    assert db.obter_credencial(con, chave, cid)["hibp_ocorrencias"] == resultado_salvo
    if senha == "nova":
        assert tela.senha_verificada == senha
        assert tela.hibp_ocorrencias == 7
    tela._mensagem.assert_not_called()
