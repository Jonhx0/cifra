"""Mostra o formulário usado para criar a primeira conta local."""

import customtkinter as ctk
from tkinter import messagebox

from core import auth, db
from ui import tema
from ui.quadro_rolavel import QuadroRolavel

_LARGURA_CAMPOS = 484
_MARGEM_EXTERNA = 12

class TelaCadastro(ctk.CTkFrame):
    """Apresenta os campos necessários para criar a conta principal."""
    def __init__(self, master, conexao, ao_cadastrar, *, ao_encontrar_conta=None):
        """Guarda a conexão e monta o formulário com a atualização do indicador de força."""
        super().__init__(master, fg_color=tema.FUNDO)

        self.conexao = conexao
        self.ao_cadastrar = ao_cadastrar
        self.ao_encontrar_conta = ao_encontrar_conta

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        self._criar_interface()
        self.valor_senha = ctk.StringVar(value=self.campo_senha.get())
        self.campo_senha.configure(textvariable=self.valor_senha)
        # Observa o texto, inclusive quando ele é colado sem usar o teclado.
        self._trace_id = self.valor_senha.trace_add("write", lambda *_: self._atualizar_forca())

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
            **tema.CARD_ELEVADO,
        )
        container.grid(
            row=0,
            column=0,
            padx=_MARGEM_EXTERNA,
            pady=20,
        )
        container.grid_columnconfigure(0, weight=1)

        titulo = tema.rotulo_logo(container, tema.PAINEL_ELEVADO)
        titulo.grid(
            row=0,
            column=0,
            padx=tema.MARGEM_CARD,
            pady=(22, 15),
            sticky="w",
        )

        divisor = ctk.CTkFrame(
            container,
            height=1,
            fg_color=tema.BORDA,
        )
        divisor.grid(
            row=1,
            column=0,
            padx=tema.MARGEM_CARD,
            pady=(0, 8),
            sticky="ew",
        )

        # Dados da conta e confirmação da senha mestra.
        self.campo_nome = self._criar_campo(
            container,
            2,
            "Nome completo",
        )
        self.campo_email = self._criar_campo(
            container,
            3,
            "E-mail",
        )
        self.campo_senha = self._criar_campo(
            container,
            4,
            "Senha mestra",
            senha=True,
        )


        # Indicador visual dos critérios atendidos pela senha.
        self.barra_forca = ctk.CTkProgressBar(
            container,
            **tema.PROGRESSO,
        )
        self.barra_forca.grid(
            row=5,
            column=0,
            padx=tema.MARGEM_CARD,
            pady=(4, 3),
            sticky="ew",
        )
        self.barra_forca.set(0)

        self.label_forca = ctk.CTkLabel(
            container,
            text="FORÇA // AGUARDANDO SENHA",
            anchor="w",
            font=tema.FONTE_MICRO_NEGRITO,
            text_color=tema.TEXTO_SECUNDARIO,
        )
        self.label_forca.grid(
            row=6,
            column=0,
            padx=tema.MARGEM_CARD,
            sticky="ew",
        )

        self.label_dica = ctk.CTkLabel(
            container,
            text="",
            anchor="w",
            wraplength=_LARGURA_CAMPOS,
            justify="left",
            font=tema.FONTE_SUBTITULO,
            text_color=tema.TEXTO_SECUNDARIO,
        )
        self.label_dica.grid(
            row=7,
            column=0,
            padx=tema.MARGEM_CARD,
            pady=(1, 8),
            sticky="ew",
        )

        self.campo_confirmacao = self._criar_campo(
            container,
            8,
            "Confirmar senha mestra",
            senha=True,
        )

        aviso_frame = ctk.CTkFrame(
            container,
            fg_color=tema.ATENCAO_FUNDO,
            corner_radius=tema.RAIO_CONTROLE,
            border_width=1,
            border_color=tema.BORDA_ATENCAO,
        )
        aviso_frame.grid(
            row=9,
            column=0,
            padx=tema.MARGEM_CARD,
            pady=(7, 9),
            sticky="ew",
        )

        aviso = ctk.CTkLabel(
            aviso_frame,
            text=(
                "A senha mestra não pode ser recuperada. "
                "Guarde-a com segurança."
            ),
            wraplength=_LARGURA_CAMPOS - 28,
            justify="left",
            anchor="w",
            font=tema.FONTE_SUBTITULO,
            text_color=tema.ATENCAO,
        )
        aviso.pack(
            padx=14,
            pady=10,
            fill="x",
        )

        self.label_erro = ctk.CTkLabel(
            container,
            text="",
            wraplength=_LARGURA_CAMPOS,
            justify="left",
            font=tema.FONTE_SUBTITULO,
            text_color=tema.PERIGO,
        )
        self.label_erro.grid(
            row=10,
            column=0,
            padx=tema.MARGEM_CARD,
            pady=(0, 8),
            sticky="w",
        )

        botao = ctk.CTkButton(
            container,
            text="Criar conta e iniciar vault",
            command=self._cadastrar,
            **tema.BOTAO_PRIMARIO,
        )
        botao.grid(
            row=11,
            column=0,
            padx=tema.MARGEM_CARD,
            pady=(0, 20),
            sticky="ew",
        )

        campos = (self.campo_nome, self.campo_email, self.campo_senha, self.campo_confirmacao)

        def ajustar_largura(evento):
            disponivel = int(area._reverse_widget_scaling(evento.width))
            margens = 2 * (_MARGEM_EXTERNA + tema.MARGEM_CARD)
            largura = max(1, min(_LARGURA_CAMPOS, disponivel - margens))
            if largura == self.campo_nome.cget("width"):
                return
            for campo in campos:
                campo.configure(width=largura)
            self.label_dica.configure(wraplength=largura)
            self.label_erro.configure(wraplength=largura)
            aviso.configure(wraplength=max(1, largura - 28))

        area.bind("<Configure>", ajustar_largura, add="+")

    def _criar_campo(
        self,
        container,
        linha,
        placeholder,
        senha=False,
    ):
        """Cria um campo de texto com o estilo comum e, se solicitado, oculta a senha."""
        campo = ctk.CTkEntry(
            container,
            placeholder_text=placeholder,
            width=_LARGURA_CAMPOS,
            show="•" if senha else "",
            **tema.CAMPO,
        )
        campo.grid(
            row=linha,
            column=0,
            padx=tema.MARGEM_CARD,
            pady=4,
            sticky="ew",
        )
        tema.vincular_foco(campo)
        campo.bind("<FocusIn>", lambda _evento: self._exibir_campo(campo), add="+")
        return campo

    def _exibir_campo(self, campo):
        """Traz para a área visível um campo selecionado pelo teclado."""
        canvas = self._area_formulario._parent_canvas
        topo = campo.winfo_rooty() - canvas.winfo_rooty()
        base = topo + campo.winfo_height()
        deslocamento = topo if topo < 0 else max(0, base - canvas.winfo_height())
        if deslocamento:
            altura_formulario = self._area_formulario.winfo_height()
            canvas.yview_moveto((canvas.canvasy(0) + deslocamento) / altura_formulario)

    def _atualizar_forca(self, _evento=None):
        """Lê a senha atual e atualiza a barra, a classificação e a dica exibidas."""
        senha = self.campo_senha.get()

        forca = auth.avaliar_forca(senha)

        self.barra_forca.set(
            forca.proporcao
        )

        nomes = {
            auth.FRACA: "Fraca",
            auth.MEDIA: "Média",
            auth.FORTE: "Forte",
        }

        cor = tema.cor_forca(forca.nivel)
        self.barra_forca.configure(progress_color=cor)
        self.label_forca.configure(
            text=f"FORÇA // {nomes[forca.nivel].upper()}",
            text_color=cor,
        )
        self.label_dica.configure(text=forca.dica)

    def _cadastrar(self):
        """Confere o formulário e a confirmação da senha antes de criar a conta."""
        nome = self.campo_nome.get().strip()
        email = self.campo_email.get().strip()
        senha = self.campo_senha.get()
        confirmacao = self.campo_confirmacao.get()

        self.label_erro.configure(
            text=""
        )

        if not nome:
            self._erro("Informe o nome.")
            return

        if not email:
            self._erro("Informe o e-mail.")
            return

        if not senha:
            self._erro("Informe a senha mestra.")
            return

        if senha != confirmacao:
            self._erro(
                "As senhas informadas não coincidem."
            )
            return

        try:
            sessao = auth.cadastrar(
                self.conexao,
                nome,
                email,
                senha,
            )

        except ValueError as erro:
            self._erro(str(erro))
            return
        except db.ErroDeBanco as erro:
            messagebox.showerror(
                "Erro ao criar conta",
                str(erro),
            )
            if (
                isinstance(erro, db.ContaJaCadastrada)
                and self.ao_encontrar_conta is not None
                and self.winfo_exists()
            ):
                self.ao_encontrar_conta()
            return

        self.ao_cadastrar(sessao)

    def _erro(self, mensagem):
        """Mostra uma mensagem de validação no próprio formulário."""
        self.label_erro.configure(
            text=mensagem
        )

    def destroy(self):
        """Remove o observador e esvazia os campos de senha ao fechar a tela."""
        self.valor_senha.trace_remove("write", self._trace_id)
        self.valor_senha.set("")
        self.campo_confirmacao.delete(0, "end")
        super().destroy()
