"""Lista as credenciais e permite buscar, abrir ou copiar uma senha."""

from bisect import bisect_left, bisect_right
from tkinter import Frame, Label, messagebox

import customtkinter as ctk

from core import cripto, db
from ui import tema
from ui.quadro_rolavel import QuadroRolavel


_MARGEM_LINHA = 4
_ALTURA_ROTULO = 24
_ALTURA_AVATAR = 38
_ESPACO_TEXTO = 8
_ESPACO_CONTROLES = 8
_LARGURA_COPIAR = 75
_LARGURA_VISUALIZAR = 94
_LARGURA_LISTA_LATERAL = 400
_LARGURA_LEGENDA_RESUMO = 176
_MARGEM_LEGENDA_RESUMO = 3
_MARGEM_CARTAO_RESUMO = 4


class TelaPainel(ctk.CTkFrame):
    """Mostra a lista e os contadores de verificação das credenciais."""
    def __init__(
        self,
        master,
        sessao,
        ao_nova_credencial,
        ao_visualizar,
        ao_copiar_senha,
        *,
        termo_busca="",
    ):
        """Guarda as ações de navegação, monta a tela e carrega a lista inicial."""
        super().__init__(
            master,
            fg_color=tema.FUNDO_CONTEUDO,
        )

        self.sessao = sessao
        self.ao_nova_credencial = ao_nova_credencial
        self.ao_visualizar = ao_visualizar
        self.ao_copiar_senha = ao_copiar_senha

        self.credenciais = []
        self._resultados = []
        self._linhas_montadas = {}
        self._tarefa_rolagem = None
        self._intervalo_montado = (0, 0)
        self._acoes_abaixo = False

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        self._criar_interface()
        self._canvas_lista = self.lista._parent_canvas
        self._janela_lista = self.lista._create_window_id
        self._vinculo_canvas = self._canvas_lista.bind("<Configure>", self._redimensionar_lista, add="+")
        # A região do canvas é lógica e não coincide com o tamanho do frame.
        self._vinculo_lista = self.lista.bind("<Configure>", self._ajustar_regiao)
        self._canvas_lista.configure(yscrollcommand=self._atualizar_barra)
        self._erro_listagem = False
        self._danificadas = 0
        self.label_integridade = ctk.CTkLabel(
            self, text="", text_color=tema.PERIGO, font=tema.FONTE_SUBTITULO,
            justify="left", anchor="w",
        )
        self.valor_busca = ctk.StringVar(value=self.campo_busca.get())
        self.campo_busca.configure(textvariable=self.valor_busca)
        if termo_busca:
            self.campo_busca.insert(0, termo_busca)
        # Observa o texto, inclusive quando ele é colado sem usar o teclado.
        self._trace_id = self.valor_busca.trace_add("write", lambda *_: self._mostrar_credenciais(self.credenciais))
        self.atualizar_lista()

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
            pady=(12, 7),
            sticky="ew",
        )
        cabecalho.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            cabecalho,
            text="CIFRA // VISÃO GERAL",
            height=18,
            font=tema.FONTE_MICRO_NEGRITO,
            text_color=tema.ACENTO_APAGADO,
            anchor="w",
        ).grid(
            row=0,
            column=0,
            sticky="w",
        )

        titulo = ctk.CTkLabel(
            cabecalho,
            text="Painel Principal",
            height=34,
            font=tema.FONTE_TITULO,
            text_color=tema.TEXTO,
        )
        titulo.grid(
            row=1,
            column=0,
            pady=(2, 0),
            sticky="w",
        )

        self.label_total = ctk.CTkLabel(
            cabecalho,
            text="0 credenciais",
            height=19,
            font=tema.FONTE_SUBTITULO,
            text_color=tema.TEXTO_SECUNDARIO,
        )
        self.label_total.grid(
            row=2,
            column=0,
            pady=(3, 0),
            sticky="w",
        )

        resumo = ctk.CTkFrame(
            self,
            fg_color="transparent",
        )
        resumo.grid(
            row=1,
            column=0,
            padx=tema.MARGEM_TELA - _MARGEM_CARTAO_RESUMO,
            pady=(0, 10),
            sticky="w",
        )
        resumo.grid_columnconfigure((0, 1, 2), weight=1, uniform="resumo")

        self.label_nao_encontradas = self._criar_resumo(
            resumo,
            0,
            "Não encontradas",
            tema.SUCESSO,
        )
        self.label_vazadas = self._criar_resumo(
            resumo,
            1,
            "Com vazamento",
            tema.PERIGO,
        )
        self.label_nao_verificadas = self._criar_resumo(
            resumo,
            2,
            "Não verificadas",
            tema.ATENCAO,
        )

        # Busca e atalho para cadastrar outra credencial.
        ferramentas = ctk.CTkFrame(
            self,
            fg_color="transparent",
        )
        ferramentas.grid(
            row=2,
            column=0,
            padx=tema.MARGEM_TELA,
            pady=(0, 10),
            sticky="ew",
        )
        ferramentas.grid_columnconfigure(0, weight=1)

        self.campo_busca = ctk.CTkEntry(
            ferramentas,
            placeholder_text="Buscar por site ou usuário...",
            **tema.CAMPO,
        )
        self.campo_busca.grid(
            row=0,
            column=0,
            padx=(0, 10),
            sticky="ew",
        )
        tema.vincular_foco(self.campo_busca)


        botao_nova = ctk.CTkButton(
            ferramentas,
            text="+ Nova credencial",
            command=self.ao_nova_credencial,
            width=166,
            **tema.BOTAO_PRIMARIO,
        )
        botao_nova.grid(
            row=0,
            column=1,
        )

        # Área rolável para mostrar as credenciais.
        self.lista = QuadroRolavel(
            self,
            **tema.SCROLL,
        )
        self.lista.grid(
            row=3,
            column=0,
            padx=tema.MARGEM_TELA,
            pady=(0, 12),
            sticky="nsew",
        )
        self.lista.grid_columnconfigure(0, weight=1)

    @staticmethod
    def _criar_resumo(master, coluna, titulo, cor):
        """Cria um cartão com o título e o contador de uma categoria de verificação."""
        bloco = ctk.CTkFrame(
            master,
            **tema.CARD_ELEVADO,
        )
        bloco.grid(
            row=0,
            column=coluna,
            padx=_MARGEM_CARTAO_RESUMO,
            sticky="nsew",
        )

        valor = ctk.CTkLabel(
            bloco,
            text="0",
            height=30,
            font=tema.FONTE_NUMERO,
            text_color=cor,
        )
        valor.pack(pady=(6, 0))

        rotulo = ctk.CTkLabel(
            bloco,
            text=titulo,
            font=(tema.FONTE_INTERFACE, 14),
            text_color=tema.TEXTO_SECUNDARIO,
            width=_LARGURA_LEGENDA_RESUMO,
            height=20,
            wraplength=_LARGURA_LEGENDA_RESUMO,
            justify="center",
        )
        rotulo.pack(fill="x", padx=_MARGEM_LEGENDA_RESUMO, pady=(1, 7))

        def ajustar_rotulo(evento):
            largura = int(bloco._reverse_widget_scaling(evento.width)) - 2 * _MARGEM_LEGENDA_RESUMO
            largura = max(1, largura)
            fonte = (tema.FONTE_INTERFACE, 13 if largura < 100 else 14)
            if rotulo.cget("wraplength") != largura or rotulo.cget("font") != fonte:
                rotulo.configure(wraplength=largura, font=fonte)

        bloco.bind("<Configure>", ajustar_rotulo, add="+")

        return valor

    def atualizar_lista(self):
        """Carrega as credenciais sem guardar suas senhas na lista e recalcula os contadores."""
        self._erro_listagem = False
        self._danificadas = 0
        self.label_integridade.configure(text="")
        self.label_integridade.grid_forget()
        try:
            self.credenciais = db.listar_credenciais(
                self.sessao.conexao,
                self.sessao.chave,
                self.sessao.id_usuario,
                incluir_senha=False,
                incluir_blob=True,
            )
        except db.CredenciaisDanificadas as erro:
            self.credenciais = erro.credenciais
            self._danificadas = len(erro.ids)
            self.label_integridade.configure(
                text=f"{self._danificadas} registro(s) não puderam ser lidos. "
                     "Os demais estão disponíveis. Preserve uma cópia do banco; nenhum registro foi excluído."
            )
        except (db.ErroDeBanco, cripto.FalhaDeAutenticacao):
            self._erro_listagem = True
            self.label_integridade.configure(text="Falha ao ler o banco. Tente abrir o painel novamente.")
            self.credenciais = []

        total = len(self.credenciais)
        self.label_total.configure(
            text=(
                f"{total} credencial"
                if total == 1
                else f"{total} credenciais"
            )
        )
        if self._erro_listagem:
            self.label_total.configure(text="Leitura indisponível")
        elif self._danificadas:
            self.label_total.configure(text=f"{total} credenciais legíveis; {self._danificadas} com erro")

        nao_encontradas = sum(
            1
            for credencial in self.credenciais
            if credencial["hibp_ocorrencias"] == 0
        )
        vazadas = sum(
            1
            for credencial in self.credenciais
            if (
                credencial["hibp_ocorrencias"]
                is not None
                and credencial["hibp_ocorrencias"] > 0
            )
        )
        nao_verificadas = total - nao_encontradas - vazadas

        self.label_nao_encontradas.configure(
            text=str(nao_encontradas)
        )
        self.label_vazadas.configure(
            text=str(vazadas)
        )
        self.label_nao_verificadas.configure(
            text=str(nao_verificadas)
        )
        if self._erro_listagem:
            for label in (self.label_nao_encontradas, self.label_vazadas, self.label_nao_verificadas):
                label.configure(text="—")

        if self._erro_listagem or self._danificadas:
            self.label_integridade.grid(row=4, column=0, padx=tema.MARGEM_TELA, pady=(0, 12), sticky="ew")

        self._mostrar_credenciais(
            self.credenciais
        )

    def _mostrar_credenciais(self, credenciais):
        """Aplica a busca e prepara a rolagem desde o início dos resultados."""
        termo = self.campo_busca.get().strip().lower()
        self._resultados = (
            [
                credencial
                for credencial in credenciais
                if (
                    termo in credencial["site"].lower()
                    or termo in credencial["usuario"].lower()
                )
            ]
            if termo else credenciais
        )

        for widget in self.lista.winfo_children():
            widget.destroy()
        self._linhas_montadas.clear()
        self._intervalo_montado = (0, 0)

        if not self._resultados:
            self._canvas_lista.coords(self._janela_lista, 0, 0)
            self._canvas_lista.itemconfigure(self._janela_lista, height=0)
            self._canvas_lista.configure(scrollregion=(0, 0, self._canvas_lista.winfo_width(), 1))
            self._canvas_lista.yview_moveto(0)
            if self._erro_listagem:
                mensagem = "Não foi possível ler as credenciais."
            elif self.credenciais:
                mensagem = "Nenhuma credencial corresponde à busca."
            elif self._danificadas:
                mensagem = "Nenhuma credencial legível."
            else:
                mensagem = "Nenhuma credencial cadastrada."
            vazio = ctk.CTkLabel(
                self.lista,
                text=mensagem,
                font=tema.FONTE_TEXTO,
                text_color=tema.TEXTO_SECUNDARIO,
            )
            vazio.grid(
                row=0,
                column=0,
                padx=20,
                pady=40,
            )
            return

        self._definir_limites_das_linhas()
        self._ajustar_regiao()
        self._canvas_lista.yview_moveto(0)
        self._mostrar_linhas_visiveis()

    def _definir_limites_das_linhas(self):
        """Calcula a posição de cada linha sem criar os cartões."""
        self._escala_linhas = self._get_widget_scaling()
        # O grid do Tk converte as alturas e cada margem para pixels inteiros.
        self._margem_linha = int(self._apply_widget_scaling(_MARGEM_LINHA))
        espaco_texto = int(self._apply_widget_scaling(_ESPACO_TEXTO))
        espaco_controles = int(self._apply_widget_scaling(_ESPACO_CONTROLES))
        altura_botao = int(self._apply_widget_scaling(tema.ALTURA_BOTAO))

        # Um rótulo nativo sem layout mede textos com várias linhas e fontes
        # de substituição sem criar os cartões fora da área visível.
        medidor = Label(self, padx=0, pady=0, borderwidth=0, highlightthickness=0)

        def alturas(textos, fonte, altura_minima):
            medidor.configure(font=self._apply_font_scaling(fonte))
            minimo = int(self._apply_widget_scaling(altura_minima))
            for texto in textos:
                medidor.configure(text=texto)
                yield max(minimo, medidor.winfo_reqheight())

        try:
            sites = list(alturas((c["site"] for c in self._resultados), tema.FONTE_TEXTO_NEGRITO, _ALTURA_ROTULO))
            usuarios = list(alturas((c["usuario"] for c in self._resultados), tema.FONTE_SUBTITULO, _ALTURA_ROTULO))
            status = list(alturas(map(self._texto_status, self._resultados), tema.FONTE_MICRO, _ALTURA_ROTULO))
            avatares = alturas((self._inicial(c) for c in self._resultados), tema.FONTE_DESTAQUE, _ALTURA_AVATAR)

            limites = [0]
            for site, usuario, estado, avatar in zip(sites, usuarios, status, avatares):
                altura_textos = site + usuario + estado + 2 * espaco_texto
                altura_avatar = avatar + 2 * espaco_controles
                altura_acoes = altura_botao + espaco_controles
                altura_item = max(altura_textos, altura_avatar, altura_acoes + espaco_controles)
                if self._acoes_abaixo:
                    altura_item = max(altura_textos, altura_avatar) + altura_acoes
                limites.append(limites[-1] + altura_item + 2 * self._margem_linha)
        finally:
            medidor.destroy()

        self._limites_linhas = limites

    def _ajustar_regiao(self, _evento=None):
        canvas = self._canvas_lista
        if self._resultados:
            regiao = (0, 0, canvas.winfo_width(), self._limites_linhas[-1])
        else:
            regiao = canvas.bbox(self._janela_lista)
        canvas.configure(scrollregion=regiao)

    def _atualizar_barra(self, inicio, fim):
        self.lista._scrollbar.set(inicio, fim)
        self._agendar_linhas()

    def _redimensionar_lista(self, _evento):
        largura = max(1, int(self._reverse_widget_scaling(self._canvas_lista.winfo_width())))
        self.label_integridade.configure(wraplength=largura)
        self._ajustar_regiao()
        self._agendar_linhas()

    def _agendar_linhas(self):
        if self._resultados and self._tarefa_rolagem is None:
            self._tarefa_rolagem = self.after_idle(self._atualizar_linhas_visiveis)

    def _atualizar_linhas_visiveis(self):
        self._tarefa_rolagem = None
        if self._resultados:
            self._mostrar_linhas_visiveis()

    def _set_scaling(self, new_widget_scaling, new_window_scaling):
        super()._set_scaling(new_widget_scaling, new_window_scaling)
        self._agendar_linhas()

    def _mostrar_linhas_visiveis(self):
        """Monta a janela visível e reaproveita os cartões que continuam nela."""
        canvas = self._canvas_lista
        mudou_escala = self._escala_linhas != self._get_widget_scaling()
        largura = canvas.winfo_width()
        acoes_abaixo = self._acoes_abaixo
        if largura > 1:
            acoes_abaixo = self._reverse_widget_scaling(largura) < _LARGURA_LISTA_LATERAL
        mudou_disposicao = acoes_abaixo != self._acoes_abaixo
        if mudou_disposicao:
            self._acoes_abaixo = acoes_abaixo
            for item in self._linhas_montadas.values():
                item.destroy()
            self._linhas_montadas.clear()
        if mudou_escala or mudou_disposicao:
            inicio, _ = canvas.yview()
            self._definir_limites_das_linhas()
            self._ajustar_regiao()
            canvas.yview_moveto(inicio)

        topo = canvas.canvasy(0)
        base = topo + canvas.winfo_height()
        primeira = max(0, bisect_right(self._limites_linhas, topo) - 1)
        ultima = min(len(self._resultados), bisect_left(self._limites_linhas, base))
        intervalo = (primeira, ultima)
        if not mudou_escala and not mudou_disposicao and intervalo == self._intervalo_montado:
            return

        self._intervalo_montado = intervalo
        origem = self._limites_linhas[primeira]
        canvas.coords(self._janela_lista, 0, origem)
        canvas.itemconfigure(self._janela_lista, height=self._limites_linhas[ultima] - origem)

        for indice in tuple(self._linhas_montadas):
            if not primeira <= indice < ultima:
                self._linhas_montadas.pop(indice).destroy()

        for indice in range(primeira, ultima):
            item = self._linhas_montadas.get(indice)
            if item is None:
                item = self._criar_item(self._resultados[indice])
                self._linhas_montadas[indice] = item
            # A posição já está em pixels e é relativa à janela interna do canvas.
            Frame.place(
                item, x=self._margem_linha, y=self._limites_linhas[indice] - origem + self._margem_linha,
                relwidth=1, width=-2 * self._margem_linha,
            )

    @staticmethod
    def _texto_status(credencial):
        """Transforma o resultado HIBP em um texto curto para a lista."""
        ocorrencias = credencial["hibp_ocorrencias"]

        if ocorrencias is None:
            return "Não verificada"

        if ocorrencias == 0:
            return "Não encontrada em vazamentos conhecidos"

        return f"Vazada — {ocorrencias:,} ocorrências"


    def _copiar_senha_credencial(self, id_credencial, blob_exibido):
        """Solicita a cópia temporária da senha da mesma versão exibida no painel."""
        try:
            credencial = db.obter_credencial(
                self.sessao.conexao,
                self.sessao.chave,
                id_credencial,
                blob_esperado=blob_exibido,
            )
        except db.ConflitoDeEdicao:
            messagebox.showwarning(
                "Credencial desatualizada",
                "A credencial mudou ou foi excluída. Reabra o painel e confira os dados antes de copiar.",
            )
            return
        except (db.ErroDeBanco, cripto.FalhaDeAutenticacao):
            messagebox.showerror(
                "Erro ao copiar senha",
                (
                    "Não foi possível abrir a credencial. "
                    "Os dados podem estar indisponíveis ou alterados."
                ),
            )
            return

        self.ao_copiar_senha(credencial["senha"])

    @staticmethod
    def _inicial(credencial):
        return credencial["site"][:1].upper() or "?"

    def _criar_item(self, credencial):
        """Cria a linha de uma credencial com seus dados e botões de ação."""
        item = ctk.CTkFrame(
            self.lista,
            fg_color=tema.PAINEL_ELEVADO,
            corner_radius=tema.RAIO_CONTROLE,
            border_width=1,
            border_color=tema.BORDA,
        )
        item.grid_columnconfigure(1, weight=1)
        colunas_texto = 2 if self._acoes_abaixo else 1

        avatar = ctk.CTkLabel(
            item,
            text=self._inicial(credencial),
            width=_ALTURA_AVATAR,
            height=_ALTURA_AVATAR,
            corner_radius=8,
            fg_color=tema.ACENTO_ESCURO,
            text_color=tema.ACENTO,
            font=tema.FONTE_DESTAQUE,
        )
        avatar.grid(
            row=0,
            column=0,
            rowspan=3,
            padx=8,
            pady=_ESPACO_CONTROLES,
        )

        site = ctk.CTkLabel(
            item,
            text=credencial["site"],
            height=_ALTURA_ROTULO,
            font=tema.FONTE_TEXTO_NEGRITO,
            text_color=tema.TEXTO,
            anchor="w",
        )
        site.grid(
            row=0,
            column=1,
            columnspan=colunas_texto,
            padx=(0, 10),
            pady=(_ESPACO_TEXTO, 0),
            sticky="ew",
        )

        usuario = ctk.CTkLabel(
            item,
            text=credencial["usuario"],
            height=_ALTURA_ROTULO,
            font=tema.FONTE_SUBTITULO,
            text_color=tema.TEXTO_SECUNDARIO,
            anchor="w",
        )
        usuario.grid(
            row=1,
            column=1,
            columnspan=colunas_texto,
            padx=(0, 10),
            sticky="ew",
        )

        ocorrencias = credencial["hibp_ocorrencias"]
        status = ctk.CTkLabel(
            item,
            text=self._texto_status(credencial),
            height=_ALTURA_ROTULO,
            font=tema.FONTE_MICRO,
            text_color=tema.cor_hibp(ocorrencias),
            anchor="w",
        )
        status.grid(
            row=2,
            column=1,
            columnspan=colunas_texto,
            padx=(0, 10),
            pady=(0, _ESPACO_TEXTO),
            sticky="ew",
        )

        botao_copiar = ctk.CTkButton(
            item,
            text="Copiar",
            width=_LARGURA_COPIAR,
            command=lambda c=credencial: (
                self._copiar_senha_credencial(c["id"], c["_blob"])
            ),
            **tema.BOTAO_FANTASMA,
        )
        botao_visualizar = ctk.CTkButton(
            item,
            text="Visualizar",
            width=_LARGURA_VISUALIZAR,
            command=lambda c=credencial: (
                self.ao_visualizar(c["id"])
            ),
            **tema.BOTAO_SECUNDARIO,
        )
        if self._acoes_abaixo:
            botao_copiar.grid(row=3, column=0, columnspan=2, padx=(4, 4), pady=(0, _ESPACO_CONTROLES), sticky="e")
            botao_visualizar.grid(row=3, column=2, padx=(4, 8), pady=(0, _ESPACO_CONTROLES), sticky="e")
        else:
            botao_copiar.grid(row=0, column=2, rowspan=3, padx=(4, 4), pady=_ESPACO_CONTROLES)
            botao_visualizar.grid(row=0, column=3, rowspan=3, padx=(4, 8), pady=_ESPACO_CONTROLES)
        return item

    def destroy(self):
        """Libera a busca e os callbacks de rolagem antes de fechar o painel."""
        self.valor_busca.trace_remove("write", self._trace_id)
        if self._tarefa_rolagem is not None:
            self.after_cancel(self._tarefa_rolagem)
        self._canvas_lista.configure(yscrollcommand="")
        self._canvas_lista.unbind("<Configure>", self._vinculo_canvas)
        self.lista.unbind("<Configure>", self._vinculo_lista)
        super().destroy()
