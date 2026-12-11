"""Mostra uma credencial e permite editar, excluir, copiar ou verificar sua senha."""

import re
import webbrowser
from datetime import datetime, timezone
from tkinter import TclError, messagebox
from tkinter.font import Font
from urllib.parse import urlparse

import customtkinter as ctk

from core import cripto, db
from ui import tema
from ui.clipboard import vincular_copia_sensivel
from ui.consulta_hibp import ConsultaHIBP, formatar_data, salvar_resultado, texto_resultado
from ui.quadro_rolavel import QuadroRolavel


_MARGEM_CONTEUDO = 18


class TelaDetalheCredencial(ctk.CTkFrame):
    """Mostra uma credencial salva e encaminha sua edição ao formulário compartilhado."""
    def __init__(
        self,
        master,
        sessao,
        id_credencial,
        ao_voltar,
        ao_feedback,
        ao_copiar_senha,
        *,
        ao_editar,
    ):
        """Prepara o modo de visualização e carrega a credencial selecionada."""
        super().__init__(
            master,
            fg_color=tema.FUNDO_CONTEUDO,
        )

        self.sessao = sessao
        self.consulta_hibp = ConsultaHIBP(self)
        self.id_credencial = id_credencial
        self.ao_voltar = ao_voltar
        self.ao_feedback = ao_feedback
        self.ao_copiar_senha = ao_copiar_senha
        self.ao_editar = ao_editar

        self.credencial_original = None
        self._retorno_after_id = None

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(1, weight=1)

        self._criar_interface()
        self.valor_senha = ctk.StringVar(value=self.campo_senha.get())
        self.campo_senha.configure(textvariable=self.valor_senha)
        self._carregar_credencial()


    def _criar_interface(self):
        """Monta os campos, botões e mensagens da tela e conecta cada ação à sua função."""
        # Título e descrição da tela.
        cabecalho = ctk.CTkFrame(
            self,
            fg_color="transparent",
        )
        cabecalho.grid(
            row=0,
            column=0,
            padx=tema.MARGEM_TELA,
            pady=(22, 14),
            sticky="ew",
        )
        cabecalho.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            cabecalho,
            text="CIFRA // DETALHE DA CREDENCIAL",
            font=tema.FONTE_MICRO_NEGRITO,
            text_color=tema.ACENTO_APAGADO,
            anchor="w",
        ).grid(
            row=0,
            column=0,
            columnspan=2,
            pady=(0, 6),
            sticky="w",
        )

        botao_voltar = ctk.CTkButton(
            cabecalho,
            text="← Voltar",
            width=82,
            command=self.ao_voltar,
            **tema.BOTAO_FANTASMA,
        )
        botao_voltar.grid(
            row=1,
            column=0,
            sticky="w",
        )

        self.label_titulo = ctk.CTkLabel(
            cabecalho,
            text="Credencial",
            font=tema.FONTE_TITULO,
            text_color=tema.TEXTO,
            anchor="w",
        )
        self.label_titulo.grid(
            row=2,
            column=0,
            columnspan=2,
            pady=(6, 0),
            sticky="ew",
        )

        self.label_modificado = ctk.CTkLabel(
            cabecalho,
            text="Última modificação: —",
            anchor="w",
            justify="left",
            font=tema.FONTE_MICRO,
            text_color=tema.TEXTO_SECUNDARIO,
        )
        self.label_modificado.grid(
            row=3,
            column=0,
            columnspan=2,
            pady=(2, 0),
            sticky="w",
        )

        # Ações disponíveis enquanto os campos estão apenas para leitura.
        self.acoes_visualizacao = ctk.CTkFrame(
            cabecalho,
            fg_color="transparent",
        )
        self.acoes_visualizacao.grid(
            row=1,
            column=1,
            sticky="e",
        )

        self.botao_editar = ctk.CTkButton(
            self.acoes_visualizacao,
            text="Editar",
            width=82,
            command=self._entrar_edicao,
            **tema.BOTAO_SECUNDARIO,
        )
        self.botao_editar.pack(side="left", padx=(0, 7))

        self.botao_excluir = ctk.CTkButton(
            self.acoes_visualizacao,
            text="Excluir",
            width=82,
            command=self._excluir,
            **tema.BOTAO_PERIGO,
        )
        self.botao_excluir.pack(side="left")
        cabecalho.bind("<Configure>", self._ajustar_titulo, add="+")

        conteudo = QuadroRolavel(
            self,
            **tema.SCROLL,
        )
        conteudo.grid(
            row=1,
            column=0,
            padx=tema.MARGEM_TELA,
            pady=(0, tema.MARGEM_TELA),
            sticky="nsew",
        )
        conteudo.grid_columnconfigure((0, 1), weight=1)

        ctk.CTkLabel(
            conteudo,
            text="DADOS DA CONTA",
            font=tema.FONTE_MICRO_NEGRITO,
            text_color=tema.ACENTO_APAGADO,
            anchor="w",
        ).grid(
            row=0,
            column=0,
            columnspan=2,
            padx=_MARGEM_CONTEUDO,
            pady=(22, 8),
            sticky="ew",
        )

        label_site = ctk.CTkLabel(
            conteudo,
            text="Site / domínio",
            anchor="w",
            font=tema.FONTE_TEXTO_NEGRITO,
            text_color=tema.TEXTO,
        )
        label_site.grid(
            row=1,
            column=0,
            padx=(_MARGEM_CONTEUDO, 10),
            pady=(0, 5),
            sticky="ew",
        )

        self.campo_site = ctk.CTkEntry(
            conteudo,
            **tema.CAMPO,
        )
        self.campo_site.grid(
            row=2,
            column=0,
            padx=(_MARGEM_CONTEUDO, 10),
            pady=(0, 8),
            sticky="ew",
        )
        tema.vincular_foco(self.campo_site)

        acoes_site = ctk.CTkFrame(
            conteudo,
            fg_color="transparent",
        )
        acoes_site.grid(
            row=3,
            column=0,
            padx=(_MARGEM_CONTEUDO, 10),
            pady=(0, 15),
            sticky="w",
        )

        botao_copiar_site = ctk.CTkButton(
            acoes_site,
            text="Copiar site",
            width=96,
            command=lambda: self._copiar_texto(
                self.campo_site.get(),
                "Site copiado.",
            ),
            **tema.BOTAO_FANTASMA,
        )
        botao_copiar_site.pack(side="left", padx=(0, 7))

        botao_abrir_site = ctk.CTkButton(
            acoes_site,
            text="Abrir site",
            width=96,
            command=self._abrir_site,
            **tema.BOTAO_FANTASMA,
        )
        botao_abrir_site.pack(side="left")

        label_usuario = ctk.CTkLabel(
            conteudo,
            text="Usuário / e-mail",
            anchor="w",
            font=tema.FONTE_TEXTO_NEGRITO,
            text_color=tema.TEXTO,
        )
        label_usuario.grid(
            row=1,
            column=1,
            padx=(10, _MARGEM_CONTEUDO),
            pady=(0, 5),
            sticky="ew",
        )

        self.campo_usuario = ctk.CTkEntry(
            conteudo,
            **tema.CAMPO,
        )
        self.campo_usuario.grid(
            row=2,
            column=1,
            padx=(10, _MARGEM_CONTEUDO),
            pady=(0, 8),
            sticky="ew",
        )
        tema.vincular_foco(self.campo_usuario)

        botao_copiar_usuario = ctk.CTkButton(
            conteudo,
            text="Copiar usuário",
            width=108,
            command=lambda: self._copiar_texto(
                self.campo_usuario.get(),
                "Usuário copiado.",
            ),
            **tema.BOTAO_FANTASMA,
        )
        botao_copiar_usuario.grid(
            row=3,
            column=1,
            padx=(10, _MARGEM_CONTEUDO),
            pady=(0, 15),
            sticky="w",
        )

        label_senha = ctk.CTkLabel(
            conteudo,
            text="Senha",
            anchor="w",
            font=tema.FONTE_TEXTO_NEGRITO,
            text_color=tema.TEXTO,
        )
        label_senha.grid(
            row=4,
            column=0,
            columnspan=2,
            padx=_MARGEM_CONTEUDO,
            pady=(4, 5),
            sticky="ew",
        )

        # Campo da senha e botões de visualização e cópia.
        linha_senha = ctk.CTkFrame(
            conteudo,
            fg_color="transparent",
        )
        linha_senha.grid(
            row=5,
            column=0,
            columnspan=2,
            padx=_MARGEM_CONTEUDO,
            sticky="ew",
        )
        linha_senha.grid_columnconfigure(0, weight=1)

        self.campo_senha = ctk.CTkEntry(
            linha_senha,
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


        acoes_senha = ctk.CTkFrame(linha_senha, fg_color="transparent")
        acoes_senha.grid(row=0, column=1, sticky="w")

        self.botao_mostrar = ctk.CTkButton(
            acoes_senha,
            text="Mostrar",
            width=80,
            command=self._alternar_visibilidade,
            **tema.BOTAO_FANTASMA,
        )
        self.botao_mostrar.pack(side="left", padx=(0, 8))

        botao_copiar_senha = ctk.CTkButton(
            acoes_senha,
            text="Copiar",
            width=80,
            command=self._copiar_senha,
            **tema.BOTAO_SECUNDARIO,
        )
        botao_copiar_senha.pack(side="left")

        # Resultado da consulta de vazamentos e botão de verificação.
        hibp_card = ctk.CTkFrame(
            conteudo,
            fg_color=tema.PAINEL_ELEVADO,
            corner_radius=tema.RAIO_CONTROLE,
            border_width=1,
            border_color=tema.BORDA,
        )
        hibp_card.grid(
            row=6,
            column=0,
            columnspan=2,
            padx=_MARGEM_CONTEUDO,
            pady=(22, 14),
            sticky="ew",
        )
        hibp_card.grid_columnconfigure(0, weight=1)

        titulo_hibp = ctk.CTkLabel(
            hibp_card,
            text="VERIFICAÇÃO DE VAZAMENTOS // HIBP",
            font=tema.FONTE_MICRO_NEGRITO,
            text_color=tema.ACENTO_APAGADO,
            anchor="w",
            justify="left",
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
            anchor="w",
            justify="left",
            wraplength=440,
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
            width=135,
            command=self._verificar_hibp,
            **tema.BOTAO_SECUNDARIO,
        )
        self.botao_hibp.grid(
            row=0,
            column=1,
            rowspan=2,
            padx=14,
            pady=12,
        )

        self.label_mensagem = ctk.CTkLabel(
            conteudo,
            text="",
            anchor="w",
            justify="left",
            font=tema.FONTE_SUBTITULO,
            text_color=tema.TEXTO_SECUNDARIO,
        )
        self.label_mensagem.grid(
            row=7,
            column=0,
            columnspan=2,
            padx=_MARGEM_CONTEUDO,
            pady=(0, 22),
            sticky="ew",
        )

        self.campo_site.configure(state="disabled")
        self.campo_usuario.configure(state="disabled")
        self.campo_senha.configure(state="disabled")

        largura_anterior = None

        def ajustar_largura(evento):
            nonlocal largura_anterior
            largura = int(conteudo._reverse_widget_scaling(evento.width))
            if largura == largura_anterior:
                return
            largura_anterior = largura
            compacto = largura < 405
            colunas = 2 if compacto else 1
            margem_site = _MARGEM_CONTEUDO if compacto else (_MARGEM_CONTEUDO, 10)
            margem_usuario = _MARGEM_CONTEUDO if compacto else (10, _MARGEM_CONTEUDO)
            coluna_usuario = 0 if compacto else 1
            linha_usuario = 4 if compacto else 1
            linha_senha_inicial = linha_usuario + 3
            label_site.grid(row=1, column=0, columnspan=colunas, padx=margem_site, pady=(0, 5), sticky="ew")
            self.campo_site.grid(row=2, column=0, columnspan=colunas, padx=margem_site, pady=(0, 8), sticky="ew")
            acoes_site.grid(row=3, column=0, columnspan=colunas, padx=margem_site, pady=(0, 15), sticky="w")
            label_usuario.grid(row=linha_usuario, column=coluna_usuario, columnspan=colunas,
                               padx=margem_usuario, pady=(0, 5), sticky="ew")
            self.campo_usuario.grid(row=linha_usuario + 1, column=coluna_usuario, columnspan=colunas,
                                    padx=margem_usuario, pady=(0, 8), sticky="ew")
            botao_copiar_usuario.grid(row=linha_usuario + 2, column=coluna_usuario, columnspan=colunas,
                                      padx=margem_usuario, pady=(0, 15), sticky="w")
            label_senha.grid(row=linha_senha_inicial, column=0, columnspan=2,
                             padx=_MARGEM_CONTEUDO, pady=(4, 5), sticky="ew")
            linha_senha.grid(row=linha_senha_inicial + 1, column=0, columnspan=2,
                             padx=_MARGEM_CONTEUDO, sticky="ew")
            hibp_card.grid(row=linha_senha_inicial + 2, column=0, columnspan=2,
                            padx=_MARGEM_CONTEUDO, pady=(22, 14), sticky="ew")
            self.label_mensagem.grid(row=linha_senha_inicial + 3, column=0, columnspan=2,
                                     padx=_MARGEM_CONTEUDO, pady=(0, 22), sticky="ew")
            if compacto:
                botao_copiar_site.pack(side="top", padx=0, pady=(0, 6), anchor="w")
                botao_abrir_site.pack(side="top", anchor="w")
                self.campo_senha.grid(row=0, column=0, columnspan=2, sticky="ew", padx=0)
                acoes_senha.grid(row=1, column=0, sticky="w", pady=(6, 0))
                self.botao_hibp.grid(row=2, column=0, rowspan=1, padx=14, pady=(0, 12), sticky="w")
            else:
                botao_copiar_site.pack(side="left", padx=(0, 7), pady=0)
                botao_abrir_site.pack(side="left")
                self.campo_senha.grid(row=0, column=0, columnspan=1, sticky="ew", padx=(0, 8))
                acoes_senha.grid(row=0, column=1, sticky="w", pady=0)
                self.botao_hibp.grid(row=0, column=1, rowspan=2, padx=14, pady=12, sticky="")

            disponivel = largura - 2 * _MARGEM_CONTEUDO
            largura_texto = max(1, disponivel - 30 - (0 if compacto else 163))
            for label in (titulo_hibp, self.label_hibp):
                label.configure(wraplength=largura_texto)
            self.label_mensagem.configure(wraplength=max(1, disponivel))

        conteudo.bind("<Configure>", ajustar_largura, add="+")


    def _ajustar_titulo(self, evento=None):
        """Mantém o título em uma linha e deixa o endereço completo no campo do site."""
        if self.credencial_original is None:
            return
        cabecalho = self.label_titulo.master
        largura = evento.width if evento is not None else cabecalho.winfo_width()
        if largura <= 1:
            return
        nome = self.credencial_original["site"] or "Credencial"
        fonte = Font(root=self, font=self.label_titulo._apply_font_scaling(tema.FONTE_TITULO))
        if fonte.measure(nome) > largura:
            inicio, fim = 0, len(nome)
            while inicio < fim:
                meio = (inicio + fim + 1) // 2
                if fonte.measure(nome[:meio] + "…") <= largura:
                    inicio = meio
                else:
                    fim = meio - 1
            nome = nome[:inicio] + "…"
        self.label_titulo.configure(text=nome)
        self.label_modificado.configure(wraplength=int(self._reverse_widget_scaling(largura)))


    def _carregar_credencial(self):
        """Lê os dados cifrados e preenche a tela, incluindo datas e resultado HIBP."""
        try:
            credencial = db.obter_credencial(
                self.sessao.conexao,
                self.sessao.chave,
                self.id_credencial,
            )
        except (db.ErroDeBanco, cripto.FalhaDeAutenticacao):
            # O aviso pode coincidir com o bloqueio. Termine a montagem da tela primeiro.
            self._retorno_after_id = self.after_idle(self._voltar_apos_erro)
            return

        self.credencial_original = credencial

        self._preencher(
            self.campo_site,
            credencial["site"],
        )
        self._preencher(
            self.campo_usuario,
            credencial["usuario"],
        )
        self._preencher(
            self.campo_senha,
            credencial["senha"],
        )

        self._ajustar_titulo()

        modificado = formatar_data(
            credencial["modificado_em"]
        )
        self.label_modificado.configure(
            text=(
                f"Última modificação: {modificado}"
                if modificado
                else "Última modificação: —"
            )
        )

        self._atualizar_label_hibp(
            credencial["hibp_ocorrencias"],
            credencial["hibp_verificado_em"],
        )

    def _voltar_apos_erro(self):
        """Informa a falha e retorna à lista se a sessão e a tela continuarem abertas."""
        self._retorno_after_id = None
        messagebox.showerror(
            "Erro ao abrir credencial",
            (
                "Não foi possível abrir esta credencial. "
                "Os dados podem estar indisponíveis ou alterados."
            ),
        )
        if self.sessao.aberta and self.winfo_exists():
            self.ao_voltar()

    @staticmethod
    def _preencher(campo, valor):
        """Troca o texto de um campo e restaura seu estado de edição anterior."""
        estado_anterior = campo.cget("state")
        campo.configure(state="normal")
        campo.delete(0, "end")
        campo.insert(0, valor)
        campo.configure(state=estado_anterior)

    def _alternar_visibilidade(self):
        """Alterna entre mostrar a senha e ocultá-la com pontos."""
        if self.campo_senha.cget("show"):
            self.campo_senha.configure(show="")
            self.botao_mostrar.configure(text="Ocultar")
        else:
            self.campo_senha.configure(show="•")
            self.botao_mostrar.configure(text="Mostrar")

    def _copiar_texto(self, texto, mensagem):
        """Copia site ou usuário para a área de transferência e informa o resultado."""
        if not texto:
            self._mensagem("Não há conteúdo para copiar.")
            return

        try:
            self.clipboard_clear()
            self.clipboard_append(texto)
        except TclError:
            self._mensagem("Não foi possível copiar. Tente novamente.")
            return
        self._mensagem(mensagem)

    def _abrir_site(self):
        """Valida um endereço HTTP ou HTTPS e tenta abri-lo no navegador padrão."""
        site = self.campo_site.get().strip()

        if not site:
            self._mensagem("Não há site para abrir.")
            return

        url = site if re.match(r"[a-zA-Z][a-zA-Z0-9+.-]*://", site) else f"https://{site}"
        try:
            endereco = urlparse(url)
            host = endereco.hostname
            endereco.port
        except ValueError:
            self._mensagem("Informe um endereço de site válido.")
            return

        if (
            endereco.scheme not in {"http", "https"}
            or not host
            or any(c.isspace() for c in url)
        ):
            self._mensagem("Informe um endereço de site válido.")
            return

        try:
            abriu = webbrowser.open(url)
        except (webbrowser.Error, OSError):
            abriu = False
        if not abriu:
            self._mensagem("Não foi possível abrir o navegador.")
            return

        self._mensagem("")

    def _copiar_senha(self):
        """Solicita a cópia temporária da senha mostrada no formulário."""
        senha = self.campo_senha.get()

        if not senha:
            self._mensagem("Não há senha para copiar.")
            return

        self.ao_copiar_senha(senha)
        self._mensagem("")


    def _entrar_edicao(self):
        """Abre o formulário com a versão que o usuário conferiu no detalhe."""
        if self.credencial_original is not None:
            self.ao_editar(self.credencial_original)

    def _excluir(self):
        """Pede confirmação e exclui a credencial somente se a sessão ainda estiver aberta."""
        confirmar = messagebox.askyesno(
            "Excluir credencial",
            (
                "Deseja excluir esta credencial?\n\n"
                "Essa ação não pode ser desfeita."
            ),
        )

        if not confirmar or not self.winfo_exists() or not self.sessao.aberta:
            return

        try:
            db.excluir_credencial(
                self.sessao.conexao,
                self.id_credencial,
                blob_esperado=self.credencial_original["_blob"],
            )
        except db.ErroDeBanco as erro:
            messagebox.showerror(
                "Erro ao excluir credencial",
                str(erro),
            )
            return

        self.ao_voltar()
        self.ao_feedback("Credencial excluída.")


    @staticmethod
    def _agora_utc():
        """Devolve a data e a hora atuais em UTC, no formato ISO."""
        return datetime.now(timezone.utc).isoformat(
            timespec="seconds"
        )

    def _atualizar_label_hibp(
        self,
        ocorrencias,
        verificado_em,
    ):
        """Mostra a quantidade de vazamentos e a data da consulta, ou informa que ela não ocorreu."""
        self.label_hibp.configure(
            text=texto_resultado(ocorrencias, verificado_em),
            text_color=tema.ATENCAO if ocorrencias is None else tema.cor_hibp(ocorrencias),
        )

    def _verificar_hibp(self):
        """Inicia a consulta em segundo plano e evita duas consultas simultâneas na mesma tela."""
        if self.consulta_hibp.ativa:
            return
        senha = self.campo_senha.get()
        if not senha:
            self._mensagem("Não há senha para verificar.")
            return
        self._mensagem("")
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
        try:
            salvar_resultado(self.sessao, self.credencial_original, ocorrencias, verificado_em)
        except (db.ErroDeBanco, cripto.FalhaDeAutenticacao):
            self._mensagem("Não foi possível salvar a verificação. Reabra a credencial.")
            return
        self._atualizar_label_hibp(ocorrencias, verificado_em)

    def destroy(self):
        """Cancela tarefas pendentes e remove referências à credencial antes de fechar."""
        self.valor_senha.set("")
        self.consulta_hibp.cancelar()
        if self._retorno_after_id is not None:
            self.after_cancel(self._retorno_after_id)
            self._retorno_after_id = None
        self.credencial_original = None
        super().destroy()


    def _mensagem(self, texto):
        """Exibe uma mensagem curta junto aos campos da credencial."""
        self.label_mensagem.configure(text=texto)
