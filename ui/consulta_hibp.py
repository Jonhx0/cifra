"""Executa a consulta HIBP sem bloquear a interface nem usar SQLite fora da thread principal."""

from datetime import datetime
from queue import Empty, Queue
from threading import Thread

from core import db, hibp


def formatar_data(valor):
    """Converte uma data ISO para a data e a hora locais exibidas na tela."""
    if not valor:
        return None
    try:
        return datetime.fromisoformat(valor).astimezone().strftime("%d/%m/%Y %H:%M")
    except ValueError:
        return valor


def texto_resultado(ocorrencias, verificado_em=None):
    """Descreve a verificação e inclui a data quando ela é exibida no formulário."""
    if ocorrencias is None:
        return "Ainda não verificada."
    texto = (
        "Não encontrada em vazamentos conhecidos."
        if ocorrencias == 0
        else f"Encontrada em bases comprometidas. Ocorrências conhecidas: {ocorrencias:,}."
    )
    data = formatar_data(verificado_em)
    if data:
        texto += f" Verificada em {data}."
    return texto


def salvar_resultado(sessao, credencial, ocorrencias, verificado_em):
    """Persiste o resultado da senha salva e renova o blob esperado pela tela."""
    novo_blob = db.atualizar_estado_hibp(
        sessao.conexao, sessao.chave, credencial["id"], ocorrencias, verificado_em,
        senha_esperada=credencial["senha"],
        blob_esperado=credencial["_blob"],
    )
    credencial.update(hibp_ocorrencias=ocorrencias, hibp_verificado_em=verificado_em, _blob=novo_blob)


def _consultar(hash_completo, fila):
    """Busca o hash e entrega apenas o resultado ou um erro para a tela."""
    try:
        ocorrencias = hibp.verificar_hash(hash_completo)
    except hibp.ErroHIBP as erro:
        fila.put((None, hibp.ErroHIBP(str(erro))))
    except Exception:
        fila.put((None, hibp.ErroHIBP("Não foi possível consultar o Have I Been Pwned.")))
    else:
        fila.put((ocorrencias, None))


class ConsultaHIBP:
    """Liga uma consulta de rede ao agendador da tela que a solicitou."""

    def __init__(self, tela):
        """Guarda a tela e inicia sem consulta ou retorno pendente."""
        self.tela = tela
        self._fila = None
        self._retorno = None
        self._after_id = None

    @property
    def ativa(self):
        """Informa se a tela ainda está aguardando uma consulta."""
        return self._fila is not None

    def iniciar(self, senha, ao_concluir):
        """Inicia uma consulta por vez e mantém a senha fora da thread de rede."""
        if self.ativa:
            return False
        self._fila = Queue()
        self._retorno = ao_concluir
        hash_completo = hibp._hash_senha(senha)
        try:
            Thread(target=_consultar, args=(hash_completo, self._fila), daemon=True).start()
        except RuntimeError:
            self._fila.put((None, hibp.ErroHIBP("Não foi possível iniciar a consulta.")))
        self._after_id = self.tela.after(50, self._receber)
        return True

    def _receber(self):
        """Entrega o resultado na thread da interface, onde o SQLite pode ser usado."""
        self._after_id = None
        if not self.ativa:
            return
        try:
            ocorrencias, erro = self._fila.get_nowait()
        except Empty:
            self._after_id = self.tela.after(50, self._receber)
            return
        retorno = self._retorno
        self._fila = None
        self._retorno = None
        retorno(ocorrencias, erro)

    def cancelar(self):
        """Descarta o retorno; uma requisição já enviada termina sem alterar a tela."""
        if self._after_id is not None:
            self.tela.after_cancel(self._after_id)
            self._after_id = None
        self._fila = None
        self._retorno = None
