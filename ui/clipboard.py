"""Controla a cópia temporária durante toda a vida da janela principal."""

import hashlib
import sys
from ctypes import c_size_t, c_uint, c_void_p, string_at
from tkinter import TclError


_WINDOWS = sys.platform == "win32"
_CF_UNICODETEXT = 13


def vincular_copia_sensivel(campo, ao_copiar):
    """Encaminha a seleção revelada pelos atalhos nativos à cópia temporária."""
    def copiar(evento, recortar=False):
        if campo.cget("show"):
            # O Tk já mascara a seleção quando a senha está oculta.
            return None

        entrada = evento.widget
        if entrada.selection_present() and (not recortar or entrada.cget("state") == "normal"):
            # Usa os mesmos índices Unicode da seleção nativa do Tk.
            texto = entrada.tk.call("tk::EntryGetSelection", entrada)
            if ao_copiar(texto) and recortar:
                entrada.delete("sel.first", "sel.last")
        return "break"

    campo.bind("<<Copy>>", copiar)
    campo.bind("<<Cut>>", lambda evento: copiar(evento, recortar=True))


def _api_clipboard_windows():
    from ctypes import windll

    clipboard, memoria = windll.user32, windll.kernel32
    clipboard.OpenClipboard.argtypes = (c_void_p,)
    clipboard.IsClipboardFormatAvailable.argtypes = (c_uint,)
    clipboard.GetClipboardData.argtypes = (c_uint,)
    clipboard.GetClipboardData.restype = c_void_p
    memoria.GlobalSize.argtypes = (c_void_p,)
    memoria.GlobalSize.restype = c_size_t
    memoria.GlobalLock.argtypes = (c_void_p,)
    memoria.GlobalLock.restype = c_void_p
    memoria.GlobalUnlock.argtypes = (c_void_p,)
    return clipboard, memoria


def _limpar_clipboard_windows(janela, hash_esperado, tamanho_esperado):
    """Compara e limpa enquanto a mesma abertura impede uma troca externa."""
    clipboard, memoria = _api_clipboard_windows()
    if not clipboard.OpenClipboard(janela):
        raise OSError("Área de transferência ocupada.")

    try:
        if not clipboard.IsClipboardFormatAvailable(_CF_UNICODETEXT):
            return
        handle = clipboard.GetClipboardData(_CF_UNICODETEXT)
        tamanho = memoria.GlobalSize(handle) if handle else 0
        if not tamanho:
            raise OSError("Texto da área de transferência indisponível.")
        if tamanho < tamanho_esperado:
            return

        endereco = memoria.GlobalLock(handle)
        if not endereco:
            raise OSError("Texto da área de transferência indisponível.")
        try:
            # Lê no máximo o tamanho do texto esperado, incluindo o terminador.
            dados = string_at(endereco, tamanho_esperado)
            corresponde = hashlib.sha256(dados).digest() == hash_esperado
        finally:
            memoria.GlobalUnlock(handle)
        if corresponde and not clipboard.EmptyClipboard():
            raise OSError("Não foi possível limpar a área de transferência.")
    finally:
        if not clipboard.CloseClipboard():
            raise OSError("Não foi possível fechar a área de transferência.")


class ClipboardTemporario:
    """Limpa o mesmo conteúdo e repete falhas transitórias por até 15 tentativas."""

    def __init__(self, janela, ao_falhar=lambda: None):
        self.janela = janela
        self.ao_falhar = ao_falhar
        self.hash = None
        self._tamanho_windows = 0
        self.timer = None
        self.tentativas = 0

    @staticmethod
    def _hash(texto):
        return hashlib.sha256(texto.encode("utf-8")).digest()

    def _cancelar_timer(self):
        if self.timer is not None:
            try:
                self.janela.after_cancel(self.timer)
            except TclError:
                pass
            self.timer = None

    def copiar(self, senha):
        self._cancelar_timer()
        try:
            self.janela.clipboard_clear()
            self.janela.clipboard_append(senha)
        except TclError:
            # Uma cópia anterior ainda pode precisar de limpeza.
            self.limpar()
            return False
        if _WINDOWS:
            # O Tk publica CF_UNICODETEXT com CRLF e terminador NUL.
            texto = senha.partition("\0")[0].replace("\n", "\r\n") + "\0"
            dados = texto.encode("utf-16-le", errors="surrogatepass")
            self.hash = hashlib.sha256(dados).digest()
            self._tamanho_windows = len(dados)
        else:
            self.hash = self._hash(senha)
        self.tentativas = 0
        self.timer = self.janela.after(30_000, self.limpar)
        return True

    def _ler_texto(self):
        try:
            return self.janela.clipboard_get()
        except TclError as erro:
            if str(erro).startswith("CLIPBOARD selection doesn't exist or form "):
                return None
            raise

    def solicitar_limpeza(self):
        """Antecipa a primeira limpeza e preserva o prazo de uma repetição."""
        if self.timer is None or self.tentativas == 0:
            self.limpar()

    def limpar(self, repetir=True):
        self._cancelar_timer()
        if self.hash is None:
            return True
        try:
            if _WINDOWS:
                _limpar_clipboard_windows(self.janela.winfo_id(), self.hash, self._tamanho_windows)
            else:
                atual = self._ler_texto()
                if isinstance(atual, str) and self._hash(atual) == self.hash:
                    self.janela.clipboard_clear()
        except (TclError, OSError):
            self.tentativas += 1
            if repetir and self.tentativas < 15:
                self.timer = self.janela.after(1000, self.limpar)
            elif repetir and self.tentativas == 15:
                self.ao_falhar()
            # Preserva a comparação para a próxima ação ou fechamento.
            return False
        self.hash = None
        self._tamanho_windows = 0
        self.tentativas = 0
        return True

    def encerrar(self):
        """Tenta limpar uma última vez; o processo encerrado não pode repetir."""
        return self.limpar(repetir=False)
