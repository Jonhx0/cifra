"""Verifica a detecção de troca do cofre por uma cópia antiga válida."""

import sqlite3
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from shutil import copyfile

import pytest

from core import db


SENHA_MESTRA = "senha-mestra-ficticia"


@pytest.fixture
def caminhos(tmp_path):
    banco = tmp_path / "cofre" / "cifra.db"
    estado = tmp_path / "referencia" / "estado.sqlite3"
    banco.parent.mkdir()
    estado.parent.mkdir()
    return banco, estado


def _cadastrar(conexao):
    return db.criar_usuario(
        conexao, "Conta fictícia", "cifra@example.invalid", SENHA_MESTRA, iteracoes=1000
    )


def _copiar_banco(origem, destino):
    with closing(sqlite3.connect(origem)) as leitor, closing(sqlite3.connect(destino)) as escritor:
        leitor.backup(escritor)


def test_bloqueia_banco_antigo_integro_e_aceita_banco_atual(caminhos, tmp_path):
    banco, estado = caminhos
    antiga = tmp_path / "versao-antiga.db"
    atual = tmp_path / "versao-atual.db"

    with closing(db.conectar(banco, caminho_estado=estado)) as conexao:
        conta, chave = _cadastrar(conexao)
        credencial = db.adicionar_credencial(conexao, chave, conta, "site", "usuario", "antiga")
    _copiar_banco(banco, antiga)

    with closing(db.conectar(banco, caminho_estado=estado)) as conexao:
        db.atualizar_credencial(conexao, chave, credencial, "site", "usuario", "nova")
    _copiar_banco(banco, atual)

    # A cópia antiga continua sendo um SQLite válido e tem a mesma conta.
    with closing(sqlite3.connect(antiga)) as conexao:
        assert conexao.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert conexao.execute("SELECT id FROM usuario").fetchone()[0] == conta

    copyfile(antiga, banco)
    with pytest.raises(db.CofreDivergente, match="cópia antiga"), closing(
        db.conectar(banco, caminho_estado=estado)
    ):
        pass

    copyfile(atual, banco)
    with closing(db.conectar(banco, caminho_estado=estado)) as conexao:
        assert db.abrir_vault(conexao, SENHA_MESTRA) == (conta, chave)
        assert db.obter_credencial(conexao, chave, credencial)["senha"] == "nova"


def test_inscreve_banco_legado_e_bloqueia_retorno_para_versao_sem_inscricao(caminhos, tmp_path):
    banco, estado = caminhos
    antes_da_inscricao = tmp_path / "legado.db"

    with closing(db.conectar(banco)) as conexao:
        conta, chave = _cadastrar(conexao)
        credencial = db.adicionar_credencial(conexao, chave, conta, "site", "usuario", "senha legada")
        blob = db.obter_credencial(conexao, chave, credencial)["_blob"]
    _copiar_banco(banco, antes_da_inscricao)

    with closing(db.conectar(banco, caminho_estado=estado)) as conexao:
        assert db.abrir_vault(conexao, SENHA_MESTRA) == (conta, chave)
        assert db.obter_credencial(conexao, chave, credencial)["_blob"] == blob

    copyfile(antes_da_inscricao, banco)
    with pytest.raises(db.CofreDivergente), closing(
        db.conectar(banco, caminho_estado=estado)
    ):
        pass


def test_cofre_inscrito_exige_referencia_existente(caminhos):
    banco, estado = caminhos
    with closing(db.conectar(banco, caminho_estado=estado)) as conexao:
        conta, chave = _cadastrar(conexao)

    referencia_original = estado.with_suffix(".original")
    estado.replace(referencia_original)
    with pytest.raises(db.ReferenciaCofreAusente, match="referência"), closing(
        db.conectar(banco, caminho_estado=estado)
    ):
        pass
    assert not estado.exists()

    referencia_original.replace(estado)
    with closing(db.conectar(banco, caminho_estado=estado)) as conexao:
        assert db.abrir_vault(conexao, SENHA_MESTRA) == (conta, chave)


def test_banco_removido_com_referencia_nao_cria_cofre_vazio(caminhos):
    banco, estado = caminhos
    with closing(db.conectar(banco, caminho_estado=estado)) as conexao:
        conta, chave = _cadastrar(conexao)

    banco_guardado = banco.with_suffix(".original")
    banco.replace(banco_guardado)
    with pytest.raises(db.CofreDivergente, match="ausente"), closing(
        db.conectar(banco, caminho_estado=estado)
    ):
        pass
    assert not banco.exists()

    banco_guardado.replace(banco)
    with closing(db.conectar(banco, caminho_estado=estado)) as conexao:
        assert db.abrir_vault(conexao, SENHA_MESTRA) == (conta, chave)


@pytest.mark.parametrize(
    ("sql", "parametros"),
    [
        ("UPDATE credencial SET blob = ? WHERE id = ?", (b"alteracao ficticia",)),
        ("DELETE FROM credencial WHERE id = ?", ()),
    ],
    ids=["blob-alterado", "linha-removida"],
)
def test_alteracao_direta_nao_avanca_referencia(caminhos, tmp_path, sql, parametros):
    banco, estado = caminhos
    banco_atual = tmp_path / "intacto.db"
    with closing(db.conectar(banco, caminho_estado=estado)) as conexao:
        conta, chave = _cadastrar(conexao)
        credencial = db.adicionar_credencial(conexao, chave, conta, "site", "usuario", "senha")
    _copiar_banco(banco, banco_atual)

    with closing(sqlite3.connect(banco)) as externo, externo:
        assert externo.execute(sql, (*parametros, credencial)).rowcount == 1

    with pytest.raises(db.CofreDivergente, match="alterado fora do Cifra"), closing(
        db.conectar(banco, caminho_estado=estado)
    ):
        pass

    copyfile(banco_atual, banco)
    with closing(db.conectar(banco, caminho_estado=estado)) as conexao:
        assert db.obter_credencial(conexao, chave, credencial)["senha"] == "senha"


def test_falha_ao_gravar_referencia_desfaz_gravacao_da_credencial(caminhos):
    banco, estado = caminhos
    with closing(db.conectar(banco, caminho_estado=estado)) as conexao:
        conta, chave = _cadastrar(conexao)
        credencial = db.adicionar_credencial(conexao, chave, conta, "site", "usuario", "antiga")
        bancos_anexos = {
            linha[1]
            for linha in conexao.execute("PRAGMA database_list")
            if linha[1] not in {"main", "temp"}
        }
        assert len(bancos_anexos) == 1
        escritas = {sqlite3.SQLITE_INSERT, sqlite3.SQLITE_UPDATE, sqlite3.SQLITE_DELETE}

        def bloquear_gravacao(codigo, _tabela, _coluna, nome_banco, _origem):
            if nome_banco in bancos_anexos and codigo in escritas:
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK

        conexao.set_authorizer(bloquear_gravacao)
        try:
            with pytest.raises(db.ErroDeBanco):
                db.atualizar_credencial(conexao, chave, credencial, "site", "usuario", "nova")
        finally:
            conexao.set_authorizer(None)

    with closing(db.conectar(banco, caminho_estado=estado)) as conexao:
        assert db.obter_credencial(conexao, chave, credencial)["senha"] == "antiga"
        db.atualizar_credencial(conexao, chave, credencial, "site", "usuario", "nova")

    with closing(db.conectar(banco, caminho_estado=estado)) as conexao:
        assert db.obter_credencial(conexao, chave, credencial)["senha"] == "nova"


def test_atualizacao_hibp_e_exclusao_preservam_referencia_atual(caminhos):
    banco, estado = caminhos
    data = "2026-11-10T12:00:00+00:00"
    with closing(db.conectar(banco, caminho_estado=estado)) as conexao:
        conta, chave = _cadastrar(conexao)
        credencial = db.adicionar_credencial(conexao, chave, conta, "site", "usuario", "senha")
        db.atualizar_estado_hibp(conexao, chave, credencial, 0, data)

    with closing(db.conectar(banco, caminho_estado=estado)) as conexao:
        assert db.obter_credencial(conexao, chave, credencial)["hibp_verificado_em"] == data
        db.excluir_credencial(conexao, credencial)

    with closing(db.conectar(banco, caminho_estado=estado)) as conexao:
        assert db.listar_credenciais(conexao, chave, conta) == []


def test_duas_conexoes_gravam_sem_divergir_da_referencia(caminhos):
    banco, estado = caminhos
    with closing(db.conectar(banco, caminho_estado=estado)) as conexao:
        conta, chave = _cadastrar(conexao)

    inicio = threading.Barrier(2)

    def adicionar(site):
        with closing(db.conectar(banco, caminho_estado=estado)) as conexao:
            inicio.wait(timeout=5)
            return db.adicionar_credencial(conexao, chave, conta, site, "usuario", "senha")

    sites = {"exemplo1.invalid", "exemplo2.invalid"}
    with ThreadPoolExecutor(max_workers=2) as executor:
        assert len(set(executor.map(adicionar, sites))) == len(sites)

    with closing(db.conectar(banco, caminho_estado=estado)) as conexao:
        assert {c["site"] for c in db.listar_credenciais(conexao, chave, conta)} == sites
