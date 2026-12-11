"""Solicita a senha mestra e mostra o bloqueio por tentativas incorretas."""

import customtkinter as ctk
from tkinter import messagebox

from core import auth, cripto, db
from ui import tema
from ui.clipboard import vincular_copia_sensivel
from ui.quadro_rolavel import QuadroRolavel


_MARGEM_CARTAO = 28


class TelaLogin(ctk.CTkFrame):
    """Recebe a senha mestra e apresenta o resultado da autenticação."""
    def __init__(
        self,
        master,
        conexao,
        usuario,
        ao_autenticar,
        ao_recuperar,
    ):
        """Guarda a conexão, cria o contador de tentativas e monta a tela de login."""
        super().__init__(master, fg_color=tema.FUNDO)

        self.conexao = conexao
        self.usuario = usuario
        self.ao_autenticar = ao_autenticar
        self.ao_recuperar = ao_recuperar


        self.controle = auth.ControleDeTentativas()
        self._bloqueio_after_id = None

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._criar_interface()

    def _criar_interface(self):
        """Monta os campos, botões e mensagens da tela e conecta cada ação à sua função."""
        area = self._area_formulario = QuadroRolavel(
            self,
            fg_color=tema.FUNDO,
            corner_radius=0,
            scrollbar_fg_color=tema.FUNDO,
            scrollbar_button_color=tema.BORDA_FORTE,
            scrollbar_button_hover_color=tema.ACENTO_APAGADO,
        )
        area.grid(row=0, column=0, sticky="nsew")
        area.centralizar_formulario()

        container = ctk.CTkFrame(
            area,
            width=520,
            **tema.CARD_ELEVADO,
        )
        container.grid(
            row=0,
            column=0,
            padx=12,
            pady=16,
        )
        container.grid_columnconfigure(0, weight=1)

        logo = tema.rotulo_logo(container, tema.PAINEL_ELEVADO)
        logo.grid(
            row=0,
            column=0,
            padx=_MARGEM_CARTAO,
            pady=(24, 3),
            sticky="w",
        )

        titulo = ctk.CTkLabel(
            container,
            text="VAULT BLOQUEADO",
            font=tema.FONTE_TITULO,
            text_color=tema.TEXTO,
        )
        titulo.grid(
            row=1,
            column=0,
            padx=_MARGEM_CARTAO,
            pady=(0, 4),
            sticky="w",
        )

        email = ctk.CTkLabel(
            container,
            text=self.usuario["email"],
            font=tema.FONTE_TEXTO,
            text_color=tema.ACENTO_TEXTO,
            wraplength=440,
            justify="left",
        )
        email.grid(
            row=2,
            column=0,
            padx=_MARGEM_CARTAO,
            pady=(0, 8),
            sticky="w",
        )

        status_frame = ctk.CTkFrame(
            container,
            fg_color=tema.ACENTO_ESCURO,
            corner_radius=tema.RAIO_PEQUENO,
            border_width=1,
            border_color=tema.BORDA_FORTE,
        )
        status_frame.grid(
            row=3,
            column=0,
            padx=_MARGEM_CARTAO,
            pady=(0, 16),
            sticky="w",
        )

        status = ctk.CTkLabel(
            status_frame,
            text="AUTENTICAÇÃO NECESSÁRIA",
            font=tema.FONTE_MICRO,
            text_color=tema.ACENTO_TEXTO,
            wraplength=420,
            justify="left",
        )
        status.pack(padx=10, pady=5)

        self.campo_senha = ctk.CTkEntry(
            container,
            placeholder_text="Senha mestra",
            width=440,
            show="•",
            **tema.CAMPO,
        )
        self.campo_senha.grid(
            row=4,
            column=0,
            padx=_MARGEM_CARTAO,
            pady=(2, 10),
            sticky="ew",
        )
        tema.vincular_foco(self.campo_senha)
        vincular_copia_sensivel(self.campo_senha, self.winfo_toplevel().clipboard_sensivel.copiar)
        self.campo_senha.bind(
            "<Return>",
            lambda _evento: self._autenticar(),
        )

        self.checkbox_mostrar = ctk.CTkCheckBox(
            container,
            text="Mostrar senha",
            command=self._alternar_visibilidade,
            **tema.CHECKBOX,
        )
        self.checkbox_mostrar.grid(
            row=5,
            column=0,
            padx=_MARGEM_CARTAO,
            pady=(0, 12),
            sticky="w",
        )

        self.label_mensagem = ctk.CTkLabel(
            container,
            text="",
            wraplength=440,
            justify="left",
            font=tema.FONTE_SUBTITULO,
            text_color=tema.PERIGO,
        )
        self.label_mensagem.grid(
            row=6,
            column=0,
            padx=_MARGEM_CARTAO,
            pady=(0, 10),
            sticky="w",
        )

        # Ação principal para autenticar e abrir o cofre.
        self.botao_entrar = ctk.CTkButton(
            container,
            text="Desbloquear vault",
            command=self._autenticar,
            **tema.BOTAO_PRIMARIO,
        )
        self.botao_entrar.grid(
            row=7,
            column=0,
            padx=_MARGEM_CARTAO,
            pady=(0, 10),
            sticky="ew",
        )

        self.botao_recuperar = ctk.CTkButton(
            container,
            text="Por que a senha não pode ser recuperada?",
            command=self.ao_recuperar,
            **tema.BOTAO_FANTASMA,
        )
        self.botao_recuperar.grid(
            row=8,
            column=0,
            padx=_MARGEM_CARTAO,
            pady=(0, 24),
            sticky="ew",
        )

    def _alternar_visibilidade(self):
        """Alterna entre mostrar a senha e ocultá-la com pontos."""
        if self.checkbox_mostrar.get():
            self.campo_senha.configure(show="")
        else:
            self.campo_senha.configure(show="•")

    def _autenticar(self):
        """Tenta abrir o cofre e apresenta erros de senha, bloqueio ou banco."""
        senha = self.campo_senha.get()

        self.label_mensagem.configure(
            text="",
            text_color=tema.PERIGO,
        )

        if not senha:
            self.label_mensagem.configure(
                text="Informe a senha mestra."
            )
            return

        try:
            sessao = auth.autenticar(
                self.conexao,
                senha,
                self.controle,
            )

        except auth.ContaBloqueada as erro:
            self.campo_senha.delete(0, "end")

            self._iniciar_contagem_bloqueio(
                erro.segundos_restantes
            )
            return

        except cripto.FalhaDeAutenticacao:
            self.campo_senha.delete(0, "end")

            self.label_mensagem.configure(
                text="Senha mestra incorreta."
            )
            return

        except db.ErroDeBanco as erro:
            messagebox.showerror(
                "Erro ao acessar o cofre",
                str(erro),
            )
            return

        self.campo_senha.delete(0, "end")

        self.ao_autenticar(sessao)

    def _iniciar_contagem_bloqueio(self, segundos):
        """Desabilita a entrada e inicia a atualização do tempo de espera."""
        if self._bloqueio_after_id is not None:
            self.after_cancel(self._bloqueio_after_id)
            self._bloqueio_after_id = None
        self.botao_entrar.configure(
            state="disabled"
        )

        self.campo_senha.configure(
            state="disabled"
        )

        self._atualizar_contagem(segundos)

    def _atualizar_contagem(self, segundos=None):
        """Consulta o tempo real restante e libera a entrada quando o bloqueio termina."""
        self._bloqueio_after_id = None
        segundos = self.controle.segundos_restantes()
        if segundos <= 0:
            self.label_mensagem.configure(
                text="Você pode tentar novamente.",
                text_color=tema.ACENTO_TEXTO,
            )

            self.botao_entrar.configure(
                state="normal"
            )

            self.campo_senha.configure(
                state="normal"
            )

            self.campo_senha.focus()
            return

        self.label_mensagem.configure(
            text=(
                "Muitas tentativas incorretas. "
                f"Tente novamente em {segundos} segundos."
            ),
            text_color=tema.ATENCAO,
        )

        self._bloqueio_after_id = self.after(1000, self._atualizar_contagem)

    def destroy(self):
        """Cancela a contagem do bloqueio antes de destruir a tela."""
        if self._bloqueio_after_id is not None:
            self.after_cancel(self._bloqueio_after_id)
            self._bloqueio_after_id = None
        super().destroy()
