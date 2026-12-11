"""Testa a consulta em segundo plano sem internet nem janela gráfica."""

from threading import Event, get_ident

from core import hibp
from ui.consulta_hibp import ConsultaHIBP


class Agendador:
    """Simula apenas o agendamento e o cancelamento usados pela consulta."""

    def __init__(self):
        """Inicia uma fila vazia de funções agendadas."""
        self.pendentes = {}
        self.proximo = 0

    def after(self, atraso, funcao):
        """Guarda a função para que o teste controle quando ela será chamada."""
        self.proximo += 1
        self.pendentes[self.proximo] = funcao
        return self.proximo

    def after_cancel(self, identificador):
        """Remove uma função que não deve mais ser executada."""
        self.pendentes.pop(identificador, None)

    def avancar(self):
        """Executa uma rodada de tarefas na thread que representa a interface."""
        atuais = list(self.pendentes.items())
        for identificador, funcao in atuais:
            self.pendentes.pop(identificador, None)
            funcao()


def test_rede_nao_bloqueia_e_retorno_roda_na_interface(monkeypatch):
    """A rede aguarda em outra thread e o retorno só ocorre quando a tela agenda."""
    iniciou, liberar, terminou = Event(), Event(), Event()
    principal = get_ident()
    recebidos = []

    def consultar(hash_completo):
        """Mantém a rede parada até o teste liberar uma resposta conhecida."""
        assert get_ident() != principal
        assert hash_completo == hibp._hash_senha("segredo")
        iniciou.set()
        assert liberar.wait(2)
        terminou.set()
        return 42

    monkeypatch.setattr(hibp, "verificar_hash", consultar)
    tela = Agendador()
    consulta = ConsultaHIBP(tela)
    try:
        assert consulta.iniciar("segredo", lambda n, e: recebidos.append((n, e, get_ident())))
        assert iniciou.wait(2)
        tela.avancar()
        assert not recebidos
        assert not consulta.iniciar("outra", lambda *_: None)
        liberar.set()
        assert terminou.wait(2)

        resultado = consulta._fila.get(timeout=2)
        consulta._fila.put(resultado)
        tela.avancar()
        assert recebidos == [(42, None, principal)]
        assert not consulta.ativa
    finally:
        liberar.set()
        consulta.cancelar()


def test_cancelar_impede_retorno_em_tela_fechada(monkeypatch):
    """A consulta pode terminar após o fechamento sem chamar a tela destruída."""
    liberar = Event()
    terminou = Event()
    recebidos = []

    def consultar(_hash):
        """Simula uma resposta que chega somente depois do cancelamento."""
        assert liberar.wait(2)
        terminou.set()
        return 0

    monkeypatch.setattr(hibp, "verificar_hash", consultar)
    tela = Agendador()
    consulta = ConsultaHIBP(tela)
    try:
        consulta.iniciar("segredo", lambda *args: recebidos.append(args))
        consulta.cancelar()
        liberar.set()
        assert terminou.wait(2)
        tela.avancar()
        assert recebidos == []
        assert not tela.pendentes
        assert not consulta.ativa
    finally:
        liberar.set()


def test_erro_da_rede_e_entregue_a_interface(monkeypatch):
    """Uma falha na thread restaura o fluxo com um erro, nunca com resultado zero."""
    def consultar(_hash):
        """Substitui a rede por uma falha controlada."""
        raise hibp.ErroHIBP("offline")

    monkeypatch.setattr(hibp, "verificar_hash", consultar)
    tela = Agendador()
    consulta = ConsultaHIBP(tela)
    recebidos = []
    consulta.iniciar("segredo", lambda *args: recebidos.append(args))
    resultado = consulta._fila.get(timeout=2)
    consulta._fila.put(resultado)
    tela.avancar()
    assert recebidos[0][0] is None
    assert isinstance(recebidos[0][1], hibp.ErroHIBP)
    assert str(recebidos[0][1]) == "offline"
    assert not consulta.ativa
