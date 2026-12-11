"""Mantém os eventos de rolagem no ciclo de vida do quadro."""

import customtkinter as ctk


class QuadroRolavel(ctk.CTkScrollableFrame):
    """Limita a rolagem à janela e libera os callbacks ao fechar o quadro."""

    def __init__(self, master, **kwargs):
        self._vinculos_rolagem = []
        super().__init__(master, **kwargs)

    def centralizar_formulario(self):
        """Centraliza o formulário quando cabe e só mostra a barra quando precisa rolar."""
        self.grid_columnconfigure(0, weight=1)
        self._parent_canvas.bind(
            "<Configure>",
            lambda evento: self.grid_rowconfigure(0, minsize=evento.height),
            add="+",
        )
        self._parent_canvas.configure(yscrollcommand=self._atualizar_barra_de_rolagem)

    def _atualizar_barra_de_rolagem(self, inicio, fim):
        self._scrollbar.set(inicio, fim)
        if float(inicio) == 0.0 and float(fim) == 1.0:
            self._scrollbar.grid_remove()
        else:
            self._scrollbar.grid()

    def bind_all(self, sequence=None, func=None, add=None):
        # O CustomTkinter registra a roda e Shift com bind_all. Eventos dos
        # widgets filhos também passam pela janela, que permite remoção por ID.
        janela = self.winfo_toplevel()
        vinculo = janela.bind(sequence, func, add)
        if callable(func):
            self._vinculos_rolagem.append((sequence, vinculo))
        return vinculo

    def destroy(self):
        janela = self.winfo_toplevel()
        for evento, vinculo in self._vinculos_rolagem:
            janela.unbind(evento, vinculo)
        self._vinculos_rolagem.clear()
        super().destroy()
