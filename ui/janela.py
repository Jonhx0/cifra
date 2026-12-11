"""Abre o banco e organiza a troca entre cadastro, login e cofre."""

import sys

import customtkinter as ctk
from tkinter import messagebox

from core import db
from ui.cadastro import TelaCadastro
from ui.login import TelaLogin
from ui.cofre import TelaCofre
from ui import tema
from ui.clipboard import ClipboardTemporario


class Cifra(ctk.CTk):
    """Controla a janela principal e o ciclo de vida da conexão e da sessão."""
    def __init__(self):
        """Configura a janela, abre o banco e escolhe a primeira tela."""
        super().__init__()

        self.title("Cifra // Local Vault")
        if sys.platform == "win32":
            self.iconbitmap(default=str(tema.RECURSOS / "cifra.ico"))
        largura_tela = self._reverse_window_scaling(self.winfo_screenwidth())
        altura_tela = self._reverse_window_scaling(self.winfo_screenheight())
        largura = max(800, min(1120, largura_tela - 48))
        altura = max(550, min(720, altura_tela - 80))
        self.geometry(f"{largura}x{altura}")
        self.minsize(800, 550)
        self.configure(fg_color=tema.FUNDO)

        self.conexao = None
        self.sessao = None
        self.tela_cofre = None
        self.clipboard_sensivel = ClipboardTemporario(self, self._avisar_falha_clipboard)

        self.protocol(
            "WM_DELETE_WINDOW",
            self._fechar_aplicacao,
        )

        try:
            self.conexao = db.conectar()
            self._iniciar()
        except db.ErroDeBanco as erro:
            self._encerrar_por_erro_banco(erro)

    def _avisar_falha_clipboard(self):
        messagebox.showwarning(
            "Área de transferência",
            "Não foi possível verificar ou limpar a senha copiada. "
            "Copie outro conteúdo para substituí-la.",
        )

    def _iniciar(self):
        """Escolhe cadastro ou login conforme a existência de uma conta local."""
        if db.existe_usuario(self.conexao):
            self._mostrar_login()
        else:
            self._mostrar_cadastro()

    def _limpar_tela(self):
        """Destrói a tela anterior e remove a referência ao cofre."""
        for widget in self.winfo_children():
            widget.destroy()
        self.tela_cofre = None


    def _mostrar_cadastro(self):
        """Abre o formulário da primeira conta."""
        self._limpar_tela()

        tela = TelaCadastro(
            self,
            self.conexao,
            self._cadastro_concluido,
            ao_encontrar_conta=self._mostrar_login,
        )

        tela.pack(
            fill="both",
            expand=True,
        )

    def _cadastro_concluido(self, sessao):
        """Guarda a sessão recém-criada e mostra o cofre."""
        self.sessao = sessao
        self._mostrar_vault_aberto()


    def _mostrar_login(self):
        """Lê os dados públicos da conta e abre a tela de autenticação."""
        self._limpar_tela()

        try:
            usuario = db.obter_usuario(
                self.conexao
            )
        except db.ErroDeBanco as erro:
            self._encerrar_por_erro_banco(erro)
            return

        tela = TelaLogin(
            self,
            self.conexao,
            usuario,
            self._login_concluido,
            self._recuperar_conta,
        )

        tela.pack(
            fill="both",
            expand=True,
        )

    def _login_concluido(self, sessao):
        """Guarda a sessão autenticada e mostra o cofre."""
        self.sessao = sessao
        self._mostrar_vault_aberto()


    def _recuperar_conta(self):
        """Explica por que a senha mestra e as credenciais não podem ser recuperadas pelo aplicativo."""
        messagebox.showwarning(
            "Recuperação da conta",
            (
                "A senha mestra do Cifra não pode ser recuperada.\n\n"
                "Ela é utilizada para derivar a chave que protege "
                "as credenciais armazenadas. O sistema não possui "
                "uma cópia da senha nem uma chave de recuperação.\n\n"
                "Sem a senha mestra, as credenciais do vault "
                "não podem ser descriptografadas."
            ),
        )


    def _mostrar_vault_aberto(self):
        """Cria a navegação do cofre usando a sessão autenticada."""
        self._limpar_tela()

        self.tela_cofre = TelaCofre(
            self,
            self.sessao,
            self._logout,
        )

        self.tela_cofre.pack(
            fill="both",
            expand=True,
        )


    def _logout(self):
        """Apaga a chave da sessão e retorna à tela de login."""
        if (
            self.sessao is not None
            and self.sessao.aberta
        ):
            self.sessao.fechar()

        self.sessao = None
        self._mostrar_login()

    def _encerrar_por_erro_banco(self, erro):
        """Informa uma falha do banco e encerra a conexão e a janela."""
        messagebox.showerror(
            "Erro no banco local",
            str(erro),
        )

        if (
            self.sessao is not None
            and self.sessao.aberta
        ):
            self.sessao.fechar()
        self.sessao = None

        if self.conexao is not None:
            try:
                self.conexao.close()
            except Exception:
                pass
            self.conexao = None


        # Aguarda o fim da construção da janela antes de destruí-la.
        self.after_idle(self.destroy)

    def _fechar_aplicacao(self):
        """Confirma dados não salvos, limpa a sessão e fecha o banco e a janela."""
        if (
            self.tela_cofre is not None
            and self.tela_cofre.winfo_exists()
            and not self.tela_cofre.confirmar_fechamento()
        ):
            return

        if (
            self.sessao is not None
            and self.sessao.aberta
        ):
            self.sessao.fechar()


        # Limpa tarefas e clipboard enquanto a janela ainda está disponível.
        self._limpar_tela()

        if self.conexao is not None:
            self.conexao.close()
            self.conexao = None

        if not self.clipboard_sensivel.encerrar():
            self._avisar_falha_clipboard()
        self.destroy()
