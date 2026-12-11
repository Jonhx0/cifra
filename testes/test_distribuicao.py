"""Verifica os layouts Windows com bancos temporários e dados fictícios."""

import hashlib
import importlib.util
import os
import sys
from contextlib import closing

import pytest

from core import db


pytestmark = pytest.mark.skipif(os.name != "nt", reason="A distribuição é para Windows.")


def carregar_banco_do_executavel(monkeypatch, pasta, perfil):
    """Carrega o módulo com o ambiente que o executável recebe ao iniciar."""
    spec = importlib.util.spec_from_file_location("db_distribuicao", db.__file__)
    modulo = importlib.util.module_from_spec(spec)
    monkeypatch.setenv("LOCALAPPDATA", str(perfil))
    with monkeypatch.context() as ambiente:
        ambiente.setattr(sys, "frozen", True, raising=False)
        ambiente.setattr(sys, "executable", str(pasta / "Cifra.exe"))
        spec.loader.exec_module(modulo)
    return modulo


def test_instalavel_preserva_banco_e_referencia_no_perfil(monkeypatch, tmp_path):
    perfil = tmp_path / "perfil"
    instalavel = carregar_banco_do_executavel(monkeypatch, tmp_path / "Programas", perfil)
    caminho = perfil / "Cifra" / "cifra.db"
    identidade = os.path.normcase(os.path.abspath(caminho))
    nome_referencia = hashlib.sha256(identidade.encode("utf-8")).hexdigest() + ".sqlite3"

    with closing(instalavel.conectar()):
        assert caminho.is_file()
        assert (perfil / "Cifra" / "referencias" / nome_referencia).is_file()


def test_portatil_preserva_cofre_ao_mover_a_pasta(monkeypatch, tmp_path):
    perfil = tmp_path / "perfil"
    pasta = tmp_path / "pendrive inicial" / "Cifra"
    pasta.mkdir(parents=True)
    (pasta / "Cifra.portatil").touch()
    portatil = carregar_banco_do_executavel(monkeypatch, pasta, perfil)

    with closing(portatil.conectar()) as conexao:
        conta, chave = portatil.criar_usuario(conexao, "Teste", "teste@example.invalid", "ficticia", iteracoes=1000)
        credencial = portatil.adicionar_credencial(conexao, chave, conta, "site", "usuário", "ficticia")

    assert (pasta / "dados" / "cifra.db").is_file()
    assert (pasta / "dados" / "referencia.sqlite3").is_file()
    assert not perfil.exists()

    destino = tmp_path / "outro caminho"
    pasta.rename(destino)
    portatil = carregar_banco_do_executavel(monkeypatch, destino, perfil)
    with closing(portatil.conectar()) as conexao:
        _, chave = portatil.abrir_vault(conexao, "ficticia")
        assert portatil.obter_credencial(conexao, chave, credencial)["usuario"] == "usuário"
        portatil.atualizar_credencial(conexao, chave, credencial, "site", "alterado", "ficticia")

    with closing(portatil.conectar()) as conexao:
        assert portatil.obter_credencial(conexao, chave, credencial)["usuario"] == "alterado"
    assert not perfil.exists()


def test_portatil_recusa_cofre_inscrito_sem_referencia(monkeypatch, tmp_path):
    pasta = tmp_path / "Cifra"
    pasta.mkdir()
    (pasta / "Cifra.portatil").touch()
    portatil = carregar_banco_do_executavel(monkeypatch, pasta, tmp_path / "perfil")
    with closing(portatil.conectar()) as conexao:
        portatil.criar_usuario(conexao, "Teste", "teste@example.invalid", "ficticia", iteracoes=1000)

    referencia = pasta / "dados" / "referencia.sqlite3"
    referencia.rename(referencia.with_suffix(".bak"))
    with pytest.raises(portatil.ReferenciaCofreAusente):
        portatil.conectar()
    assert not referencia.exists()
