"""Compartilha o formulário de criação e edição de uma credencial."""

from datetime import datetime, timezone
from tkinter import messagebox

import customtkinter as ctk

from core import auth, cripto, db, gerador
from ui import tema
from ui.clipboard import vincular_copia_sensivel
from ui.consulta_hibp import ConsultaHIBP, salvar_resultado, texto_resultado
from ui.quadro_rolavel import QuadroRolavel


_MARGEM_FORMULARIO = 20


class TelaNovaCredencial(ctk.CTkFrame):
    """Reúne os campos e as ações para criar ou editar uma credencial."""
    def __init__(
        self,
        master,
        sessao,
        ao_salvar,
        ao_cancelar,
        ao_copiar_senha,
        *,
        credencial=None,
    ):
        """Prepara o formulário e, na edição, parte da versão lida no detalhe."""
        super().__init__(
            master,
            fg_color=tema.FUNDO_CONTEUDO,
        )

        self.sessao = sessao
        self.consulta_hibp = ConsultaHIBP(self)
        self.ao_salvar = ao_salvar
        self.ao_cancelar = ao_cancelar
        self.ao_copiar_senha = ao_copiar_senha
        self.credencial_original = credencial

        self.hibp_ocorrencias = None
        self.hibp_verificado_em = None
        self.senha_verificada = None
        self.salva = False

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self._criar_interface()
        if credencial is not None:
            self.campo_site.insert(0, credencial["site"])
            self.campo_usuario.insert(0, credencial["usuario"])
            self.campo_senha.insert(0, credencial["senha"])
            self._atualizar_forca()
        self.valor_senha = ctk.StringVar(value=self.campo_senha.get())
        self.campo_senha.configure(textvariable=self.valor_senha)
        # Observa o texto, inclusive quando ele é colado sem usar o teclado.
        self._trace_id = self.valor_senha.trace_add("write", lambda *_: self._atualizar_forca())

    def _criar_interface(self):
        """Monta os campos, botões e mensagens da tela e conecta cada ação à sua função."""
        editando = self.credencial_original is not None
        # Título e descrição da tela.
        cabecalho = ctk.CTkFrame(
            self,
            fg_color="transparent",
        )
        cabecalho.grid(
            row=0,
            column=0,
            padx=tema.MARGEM_TELA,
            pady=(18, 12),
            sticky="ew",
        )

        ctk.CTkLabel(
            cabecalho,
            text="CIFRA // EDITAR REGISTRO" if editando else "CIFRA // NOVO REGISTRO",
            height=22,
            font=tema.FONTE_MICRO_NEGRITO,
            text_color=tema.ACENTO_APAGADO,
            anchor="w",
        ).pack(anchor="w")

        titulo = ctk.CTkLabel(
            cabecalho,
            text="Editar Credencial" if editando else "Nova Credencial",
            font=tema.FONTE_TITULO,
            text_color=tema.TEXTO,
        )
        titulo.pack(anchor="w", pady=(2, 0))

        if editando:
            ctk.CTkLabel(
                cabecalho,
                text="Atualize os dados deste acesso.",
                font=tema.FONTE_SUBTITULO,
                text_color=tema.TEXTO_SECUNDARIO,
            ).pack(anchor="w", pady=(3, 0))

        formulario = QuadroRolavel(
            self,
            **tema.SCROLL,
        )
        formulario.grid(
            row=1,
            column=0,
            padx=tema.MARGEM_TELA,
            pady=(0, tema.MARGEM_TELA),
            sticky="nsew",
        )
        formulario.grid_columnconfigure((0, 1), weight=1)

        ctk.CTkLabel(
            formulario,
            text="IDENTIFICAÇÃO",
            height=22,
            font=tema.FONTE_MICRO_NEGRITO,
            text_color=tema.ACENTO_APAGADO,
            anchor="w",
        ).grid(
            row=0,
            column=0,
            columnspan=2,
            padx=_MARGEM_FORMULARIO,
            pady=(14, 6),
            sticky="ew",
        )

        ctk.CTkLabel(
            formulario,
            text="Site / domínio",
            height=22,
            anchor="w",
            font=tema.FONTE_TEXTO_NEGRITO,
            text_color=tema.TEXTO,
        ).grid(
            row=1,
            column=0,
            padx=(_MARGEM_FORMULARIO, 10),
            pady=(0, 5),
            sticky="ew",
        )
        self.campo_site = ctk.CTkEntry(
            formulario,
            placeholder_text="exemplo.com",
            **tema.CAMPO,
        )
        self.campo_site.grid(
            row=2,
            column=0,
            padx=(_MARGEM_FORMULARIO, 10),
            pady=(0, 12),
            sticky="ew",
        )
        tema.vincular_foco(self.campo_site)

        ctk.CTkLabel(
            formulario,
            text="Usuário / e-mail",
            height=22,
            anchor="w",
            font=tema.FONTE_TEXTO_NEGRITO,
            text_color=tema.TEXTO,
        ).grid(
            row=1,
            column=1,
            padx=(10, _MARGEM_FORMULARIO),
            pady=(0, 5),
            sticky="ew",
        )
        self.campo_usuario = ctk.CTkEntry(
            formulario,
            placeholder_text="usuario@exemplo.com",
            **tema.CAMPO,
        )
        self.campo_usuario.grid(
            row=2,
            column=1,
            padx=(10, _MARGEM_FORMULARIO),
            pady=(0, 12),
            sticky="ew",
        )
        tema.vincular_foco(self.campo_usuario)

        ctk.CTkFrame(
            formulario,
            height=1,
            fg_color=tema.BORDA,
        ).grid(
            row=3,
            column=0,
            columnspan=2,
            padx=_MARGEM_FORMULARIO,
            pady=(2, 10),
            sticky="ew",
        )

        ctk.CTkLabel(
            formulario,
            text="CREDENCIAL",
            height=22,
            font=tema.FONTE_MICRO_NEGRITO,
            text_color=tema.ACENTO_APAGADO,
            anchor="w",
        ).grid(
            row=4,
            column=0,
            columnspan=2,
            padx=_MARGEM_FORMULARIO,
            pady=(0, 5),
            sticky="ew",
        )

        ctk.CTkLabel(
            formulario,
            text="Senha",
            height=22,
            anchor="w",
            font=tema.FONTE_TEXTO_NEGRITO,
            text_color=tema.TEXTO,
        ).grid(
            row=5,
            column=0,
            columnspan=2,
            padx=_MARGEM_FORMULARIO,
            pady=(0, 5),
            sticky="ew",
        )

        # Campo da senha e botões de mostrar, copiar ou gerar.
        linha_senha = ctk.CTkFrame(
            formulario,
            fg_color="transparent",
        )
        linha_senha.grid(
            row=6,
            column=0,
            columnspan=2,
            padx=_MARGEM_FORMULARIO,
            sticky="ew",
        )
        linha_senha.grid_columnconfigure(0, weight=1)

        self.campo_senha = ctk.CTkEntry(
            linha_senha,
            placeholder_text="Senha da conta",
            show="•",
            **tema.CAMPO,
        )
        self.campo_senha.grid(
            row=0,
            column=0,
            padx=(0, 8),
            sticky="ew",
        )
        tema.vincular_foco(self.campo_senha)
        vincular_copia_sensivel(self.campo_senha, self.ao_copiar_senha)


        self.botao_mostrar = ctk.CTkButton(
            linha_senha,
            text="Mostrar",
            width=80,
            command=self._alternar_visibilidade,
            **tema.BOTAO_FANTASMA,
        )
        self.botao_mostrar.grid(row=0, column=1, padx=(0, 8))

        botao_copiar = ctk.CTkButton(
            linha_senha,
            text="Copiar",
            width=80,
            command=self._copiar_senha,
            **tema.BOTAO_FANTASMA,
        )
        botao_copiar.grid(row=0, column=2, padx=(0, 8))

        botao_gerar = ctk.CTkButton(
            linha_senha,
            text="Gerar",
            width=80,
            command=self._gerar_senha,
            **tema.BOTAO_SECUNDARIO,
        )
        botao_gerar.grid(row=0, column=3)

        linha_gerador = ctk.CTkFrame(
            formulario,
            fg_color="transparent",
        )
        linha_gerador.grid(
            row=7,
            column=0,
            columnspan=2,
            padx=_MARGEM_FORMULARIO,
            pady=(8, 4),
            sticky="w",
        )
        ctk.CTkLabel(
            linha_gerador,
            text="Comprimento",
            font=tema.FONTE_SUBTITULO,
            text_color=tema.TEXTO_SECUNDARIO,
        ).pack(side="left", padx=(0, 8))

        self.seletor_comprimento = ctk.CTkOptionMenu(
            linha_gerador,
            values=["12", "16", "20", "24"],
            width=88,
            **tema.OPTION_MENU,
        )
        self.seletor_comprimento.set("16")
        self.seletor_comprimento.pack(side="left")

        # Indicador visual dos critérios atendidos pela senha.
        self.barra_forca = ctk.CTkProgressBar(
            formulario,
            **tema.PROGRESSO,
        )
        self.barra_forca.grid(
            row=8,
            column=0,
            columnspan=2,
            padx=_MARGEM_FORMULARIO,
            pady=(8, 3),
            sticky="ew",
        )
        self.barra_forca.set(0)

        self.label_forca = ctk.CTkLabel(
            formulario,
            text="FORÇA // AGUARDANDO SENHA",
            height=22,
            anchor="w",
            font=tema.FONTE_MICRO_NEGRITO,
            text_color=tema.TEXTO_SECUNDARIO,
        )
        self.label_forca.grid(
            row=9,
            column=0,
            columnspan=2,
            padx=_MARGEM_FORMULARIO,
            sticky="ew",
        )

        self.label_dica = ctk.CTkLabel(
            formulario,
            text="",
            height=22,
            anchor="w",
            font=tema.FONTE_SUBTITULO,
            text_color=tema.TEXTO_SECUNDARIO,
        )
        self.label_dica.grid(
            row=10,
            column=0,
            columnspan=2,
            padx=_MARGEM_FORMULARIO,
            pady=(0, 10),
            sticky="ew",
        )

        # Resultado da consulta de vazamentos e botão de verificação.
        hibp_card = ctk.CTkFrame(
            formulario,
            fg_color=tema.PAINEL_ELEVADO,
            corner_radius=tema.RAIO_CONTROLE,
            border_width=1,
            border_color=tema.BORDA,
        )
        hibp_card.grid(
            row=11,
            column=0,
            columnspan=2,
            padx=_MARGEM_FORMULARIO,
            pady=(3, 12),
            sticky="ew",
        )
        hibp_card.grid_columnconfigure(0, weight=1)

        titulo_hibp = ctk.CTkLabel(
            hibp_card,
            text="VERIFICAÇÃO DE VAZAMENTOS // HIBP",
            height=22,
            font=tema.FONTE_MICRO_NEGRITO,
            text_color=tema.ACENTO_APAGADO,
            anchor="w",
        )
        titulo_hibp.grid(
            row=0,
            column=0,
            padx=14,
            pady=(12, 2),
            sticky="ew",
        )

        self.label_hibp = ctk.CTkLabel(
            hibp_card,
            text="Ainda não verificada.",
            height=22,
            anchor="w",
            font=tema.FONTE_SUBTITULO,
            text_color=tema.ATENCAO,
        )
        self.label_hibp.grid(
            row=1,
            column=0,
            padx=14,
            pady=(0, 12),
            sticky="ew",
        )

        self.botao_hibp = ctk.CTkButton(
            hibp_card,
            text="Verificar agora",
            command=self._verificar_hibp,
            width=135,
            **tema.BOTAO_SECUNDARIO,
        )
        self.botao_hibp.grid(
            row=0,
            column=1,
            rowspan=2,
            padx=14,
            pady=12,
        )

        self.label_erro = ctk.CTkLabel(
            formulario,
            text="",
            font=tema.FONTE_SUBTITULO,
            text_color=tema.PERIGO,
        )
        acoes = ctk.CTkFrame(
            formulario,
            fg_color="transparent",
        )
        acoes.grid(
            row=13,
            column=0,
            columnspan=2,
            padx=_MARGEM_FORMULARIO,
            pady=(0, 18),
            sticky="e",
        )

        botao_cancelar = ctk.CTkButton(
            acoes,
            text="Cancelar",
            command=self.ao_cancelar,
            width=110,
            **tema.BOTAO_FANTASMA,
        )
        botao_cancelar.pack(side="left", padx=(0, 10))

        botao_salvar = ctk.CTkButton(
            acoes,
            text="Salvar alterações" if editando else "Salvar credencial",
            command=self._salvar,
            width=155,
            **tema.BOTAO_PRIMARIO,
        )
        botao_salvar.pack(side="left")

        botoes_senha = (self.botao_mostrar, botao_copiar, botao_gerar)
        largura_anterior = None
        controles_em_coluna = False

        def ajustar_largura(evento):
            nonlocal largura_anterior, controles_em_coluna
            largura = formulario._reverse_widget_scaling(evento.width)
            if largura == largura_anterior:
                return
            largura_anterior = largura
            disponivel = largura - 2 * _MARGEM_FORMULARIO
            largura_linha = 3 * 8 + formulario._reverse_widget_scaling(sum(
                controle.winfo_reqwidth() for controle in (self.campo_senha, *botoes_senha)
            ))
            estreito = disponivel < largura_linha
            # A caixa de consulta reserva espaço para o botão só quando está na lateral.
            largura_texto = max(1, int(disponivel - 30 - (0 if estreito else 163)))
            for label in (titulo_hibp, self.label_hibp):
                label.configure(wraplength=largura_texto, justify="left")
            self.label_dica.configure(wraplength=max(1, int(disponivel)), justify="left")
            self.label_erro.configure(wraplength=max(1, int(disponivel)), justify="left")

            if estreito == controles_em_coluna:
                return
            controles_em_coluna = estreito
            self.campo_senha.grid(row=0, column=0, sticky="ew", padx=0 if estreito else (0, 8))
            for indice, botao in enumerate(botoes_senha, 1):
                botao.grid(
                    row=indice if estreito else 0,
                    column=0 if estreito else indice,
                    sticky="w" if estreito else "",
                    padx=0 if estreito or botao is botao_gerar else (0, 8),
                    pady=(6, 0) if estreito else 0,
                )
            self.botao_hibp.grid(
                row=2 if estreito else 0,
                column=0 if estreito else 1,
                rowspan=1 if estreito else 2,
                sticky="w" if estreito else "",
                padx=14,
                pady=(0, 12) if estreito else 12,
            )
            botao_cancelar.pack(
                side="top" if estreito else "left",
                anchor="e" if estreito else "center",
                padx=0 if estreito else (0, 10),
                pady=(0, 8) if estreito else 0,
            )
            botao_salvar.pack(
                side="top" if estreito else "left",
                anchor="e" if estreito else "center",
            )

        formulario.bind("<Configure>", ajustar_largura, add="+")


    def _alternar_visibilidade(self):
        """Alterna entre mostrar a senha e ocultá-la com pontos."""
        if self.campo_senha.cget("show"):
            self.campo_senha.configure(show="")
            self.botao_mostrar.configure(text="Ocultar")
        else:
            self.campo_senha.configure(show="•")
            self.botao_mostrar.configure(text="Mostrar")

    def _gerar_senha(self):
        """Gera uma senha no tamanho escolhido e atualiza o campo e o indicador de força."""
        comprimento = int(
            self.seletor_comprimento.get()
        )
        senha = gerador.gerar_senha(comprimento)

        self.campo_senha.delete(0, "end")
        self.campo_senha.insert(0, senha)
        self._atualizar_forca()

    def _copiar_senha(self):
        """Solicita a cópia temporária da senha mostrada no formulário."""
        senha = self.campo_senha.get()

        if not senha:
            self._erro("Não há senha para copiar.")
            return

        self.ao_copiar_senha(senha)
        self._erro("")

    def _atualizar_forca(
        self,
        _evento=None,
    ):
        """Atualiza a força e exibe apenas a verificação que se aplica à senha atual."""
        senha = self.campo_senha.get()
        forca = auth.avaliar_forca(senha)

        self.barra_forca.set(forca.proporcao)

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

        if self.credencial_original is None and senha != self.senha_verificada:
            self.hibp_ocorrencias = None
            self.hibp_verificado_em = None
            self.senha_verificada = None

        self._exibir_resultado_hibp(*self._estado_hibp(senha))

    def _estado_hibp(self, senha):
        """Retorna o resultado em memória ou o resultado já salvo para essa senha."""
        if senha == self.senha_verificada:
            return self.hibp_ocorrencias, self.hibp_verificado_em
        original = self.credencial_original
        if original is not None and senha == original["senha"]:
            return original["hibp_ocorrencias"], original["hibp_verificado_em"]
        return None, None

    def _exibir_resultado_hibp(self, ocorrencias, verificado_em):
        data = verificado_em if self.credencial_original is not None else None
        self.label_hibp.configure(
            text=texto_resultado(ocorrencias, data),
            text_color=tema.ATENCAO if ocorrencias is None else tema.cor_hibp(ocorrencias),
        )

    @staticmethod
    def _agora_utc():
        """Devolve a data e a hora atuais em UTC, no formato ISO."""
        return datetime.now(timezone.utc).isoformat(
            timespec="seconds"
        )

    def _verificar_hibp(self):
        """Inicia a consulta em segundo plano e evita duas consultas simultâneas na mesma tela."""
        if self.consulta_hibp.ativa:
            return
        senha = self.campo_senha.get()
        if not senha:
            self._erro("Informe uma senha antes de verificar.")
            return
        self._erro("")
        self.botao_hibp.configure(state="disabled", text="Verificando...")
        self.consulta_hibp.iniciar(
            senha, lambda ocorrencias, erro: self._receber_hibp(senha, ocorrencias, erro)
        )

    def _receber_hibp(self, senha, ocorrencias, erro):
        """Aplica o resultado somente se ele ainda pertence à senha atual e à sessão aberta."""
        self.botao_hibp.configure(state="normal", text="Verificar agora")
        if not self.sessao.aberta or senha != self.campo_senha.get():
            return
        if erro is not None:
            self.label_hibp.configure(text=str(erro), text_color=tema.PERIGO)
            return
        verificado_em = self._agora_utc()
        original = self.credencial_original
        if original is not None and senha == original["senha"]:
            try:
                salvar_resultado(self.sessao, original, ocorrencias, verificado_em)
            except (db.ErroDeBanco, cripto.FalhaDeAutenticacao):
                self._erro("Não foi possível salvar a verificação. Reabra a credencial.")
                return
        else:
            self.hibp_ocorrencias = ocorrencias
            self.hibp_verificado_em = verificado_em
            self.senha_verificada = senha
        self._exibir_resultado_hibp(ocorrencias, verificado_em)

    def destroy(self):
        """Descarta a consulta pendente e limpa o campo de senha antes de fechar."""
        self.valor_senha.trace_remove("write", self._trace_id)
        self.valor_senha.set("")
        self.consulta_hibp.cancelar()
        self.senha_verificada = None
        self.credencial_original = None
        super().destroy()


    def _salvar(self):
        """Valida os campos e grava a credencial com a verificação que pertence à senha atual."""
        site = self.campo_site.get().strip()
        usuario = self.campo_usuario.get().strip()
        senha = self.campo_senha.get()

        self._erro("")

        if not site:
            self._erro("Informe o site ou domínio.")
            return

        if not usuario:
            self._erro("Informe o usuário ou e-mail.")
            return

        if not senha:
            self._erro("Informe a senha.")
            return

        ocorrencias, verificado_em = self._estado_hibp(senha)
        original = self.credencial_original
        estado_hibp = {
            "hibp_ocorrencias": ocorrencias,
            "hibp_verificado_em": verificado_em,
        }

        try:
            if original is None:
                db.adicionar_credencial(
                    self.sessao.conexao, self.sessao.chave, self.sessao.id_usuario,
                    site, usuario, senha, **estado_hibp,
                )
            else:
                db.atualizar_credencial(
                    self.sessao.conexao, self.sessao.chave, original["id"],
                    site, usuario, senha, blob_esperado=original["_blob"], **estado_hibp,
                )
        except db.ErroDeBanco as erro:
            messagebox.showerror(
                "Erro ao salvar credencial" if original is None else "Erro ao alterar credencial",
                str(erro),
            )
            return

        self.salva = True
        self.ao_salvar()


    def confirmar_saida(self):
        """Pede confirmação quando sair da tela descartaria dados ainda não salvos."""
        if self.salva:
            return True

        dados = (
            self.campo_site.get().strip(),
            self.campo_usuario.get().strip(),
            self.campo_senha.get(),
        )
        original = self.credencial_original
        if original is not None:
            if dados == (original["site"], original["usuario"], original["senha"]):
                return True
            return messagebox.askyesno(
                "Descartar alterações?",
                "Há alterações ainda não salvas.\n\nDeseja descartá-las e sair desta tela?",
            )

        if not any(dados):
            return True

        return messagebox.askyesno(
            "Descartar credencial?",
            (
                "Há dados ainda não salvos.\n\n"
                "Deseja descartá-los e sair desta tela?"
            ),
        )

    def _erro(self, mensagem):
        """Mostra uma mensagem de validação no próprio formulário."""
        self.label_erro.configure(text=mensagem)
        if mensagem:
            self.label_erro.grid(
                row=12,
                column=0,
                columnspan=2,
                padx=_MARGEM_FORMULARIO,
                pady=(0, 8),
                sticky="w",
            )
        else:
            self.label_erro.grid_forget()
