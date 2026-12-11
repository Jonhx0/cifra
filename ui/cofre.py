"""Mantém a navegação, os avisos, o bloqueio automático e a limpeza de senhas copiadas."""


import customtkinter as ctk

from ui.painel import TelaPainel
from ui.nova_credencial import TelaNovaCredencial
from ui.detalhe_credencial import TelaDetalheCredencial
from ui import tema


SEGUNDOS_INATIVIDADE = 5 * 60


class TelaCofre(ctk.CTkFrame):
    """Organiza as telas autenticadas e os recursos comuns da sessão."""
    def __init__(
        self,
        master,
        sessao,
        ao_logout,
    ):
        """Guarda a sessão, monta a navegação e inicia os controles de inatividade e clipboard."""
        super().__init__(master, fg_color=tema.FUNDO_CONTEUDO)

        self.sessao = sessao
        self.ao_logout = ao_logout

        self.tela_atual = None
        self._termo_busca_painel = ""

        self._aviso_frame = None
        self._aviso_after_id = None

        self._inatividade_after_id = None
        self._bindings_atividade = []

        self._clipboard = self.winfo_toplevel().clipboard_sensivel

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=1)

        self._criar_barra_lateral()
        self._criar_area_conteudo()
        self._ativar_controle_inatividade()

        self.mostrar_painel()


    def _criar_barra_lateral(self):
        """Monta a marca, os atalhos de navegação e o botão de bloqueio."""
        self.sidebar = ctk.CTkFrame(
            self,
            width=tema.LARGURA_SIDEBAR,
            corner_radius=0,
            fg_color=tema.SIDEBAR,
            border_width=0,
        )
        self.sidebar.grid(
            row=0,
            column=0,
            sticky="nsw",
        )
        self.sidebar.grid_propagate(False)

        bloco_marca = ctk.CTkFrame(
            self.sidebar,
            fg_color="transparent",
        )
        bloco_marca.pack(
            padx=18,
            pady=(22, 16),
            fill="x",
        )

        logo = tema.rotulo_logo(bloco_marca, tema.SIDEBAR)
        logo.pack(anchor="w")

        ctk.CTkLabel(
            bloco_marca,
            text="LOCAL VAULT",
            font=tema.FONTE_MICRO,
            text_color=tema.TEXTO_APAGADO,
            anchor="w",
        ).pack(anchor="w", pady=(2, 0))

        ctk.CTkFrame(
            self.sidebar,
            height=1,
            fg_color=tema.BORDA,
        ).pack(
            padx=18,
            pady=(0, 14),
            fill="x",
        )

        ctk.CTkLabel(
            self.sidebar,
            text="NAVEGAÇÃO",
            font=tema.FONTE_MICRO_NEGRITO,
            text_color=tema.TEXTO_APAGADO,
            anchor="w",
        ).pack(
            padx=20,
            pady=(0, 7),
            fill="x",
        )

        self.botao_painel = ctk.CTkButton(
            self.sidebar,
            text="Painel",
            command=self.mostrar_painel,
            anchor="w",
            height=tema.ALTURA_BOTAO,
            corner_radius=tema.RAIO_CONTROLE,
            font=tema.FONTE_TEXTO_NEGRITO,
            **tema.estilo_nav(False),
        )
        self.botao_painel.pack(
            padx=14,
            pady=4,
            fill="x",
        )

        self.botao_nova = ctk.CTkButton(
            self.sidebar,
            text="Nova credencial",
            command=self.mostrar_nova_credencial,
            anchor="w",
            height=tema.ALTURA_BOTAO,
            corner_radius=tema.RAIO_CONTROLE,
            font=tema.FONTE_TEXTO_NEGRITO,
            **tema.estilo_nav(False),
        )
        self.botao_nova.pack(
            padx=14,
            pady=4,
            fill="x",
        )

        # Área inferior com a informação da sessão e o bloqueio manual.
        rodape = ctk.CTkFrame(
            self.sidebar,
            fg_color="transparent",
        )
        rodape.pack(
            side="bottom",
            padx=14,
            pady=(0, 16),
            fill="x",
        )

        ctk.CTkLabel(
            rodape,
            text="SESSÃO LOCAL // 5 MIN",
            font=tema.FONTE_MICRO,
            text_color=tema.TEXTO_APAGADO,
            anchor="w",
        ).pack(
            padx=5,
            pady=(0, 7),
            fill="x",
        )

        bloqueio = ctk.CTkButton(
            rodape,
            text="Bloquear vault",
            command=self._solicitar_logout,
            anchor="w",
            **tema.BOTAO_FANTASMA,
        )
        bloqueio.pack(fill="x")

    def _criar_area_conteudo(self):
        """Reserva a área central onde as telas do cofre serão exibidas."""
        self.conteudo = ctk.CTkFrame(
            self,
            corner_radius=0,
            fg_color=tema.FUNDO_CONTEUDO,
        )
        self.conteudo.grid(
            row=0,
            column=1,
            sticky="nsew",
        )
        self.conteudo.grid_rowconfigure(0, weight=1)
        self.conteudo.grid_columnconfigure(0, weight=1)

    def _marcar_navegacao(self, ativo):
        """Aplica o destaque visual ao botão da seção aberta."""
        self.botao_painel.configure(
            **tema.estilo_nav(ativo == "painel")
        )
        self.botao_nova.configure(
            **tema.estilo_nav(ativo == "nova")
        )

    def _limpar_conteudo(self):
        """Destrói o formulário atual antes de abrir outra seção."""
        for widget in self.conteudo.winfo_children():
            widget.destroy()
        self.tela_atual = None

    def _pode_trocar_tela(self):
        """Confirma o descarte de alterações e verifica se a sessão continuou aberta."""
        if self.tela_atual is None:
            return True

        confirmar = getattr(
            self.tela_atual,
            "confirmar_saida",
            None,
        )

        if confirmar is None:
            return True

        confirmado = bool(confirmar())
        return confirmado and bool(self.winfo_exists()) and self.sessao.aberta


    def mostrar_aviso(
        self,
        mensagem,
        duracao=2500,
    ):
        """Exibe uma notificação temporária sem abrir uma janela de confirmação."""
        if self._aviso_after_id is not None:
            try:
                self.after_cancel(self._aviso_after_id)
            except Exception:
                pass
            self._aviso_after_id = None

        if (
            self._aviso_frame is not None
            and self._aviso_frame.winfo_exists()
        ):
            self._aviso_frame.destroy()

        self._aviso_frame = ctk.CTkFrame(
            self,
            fg_color=tema.PAINEL_ELEVADO,
            corner_radius=tema.RAIO_CONTROLE,
            border_width=1,
            border_color=tema.ACENTO_APAGADO,
        )

        label = ctk.CTkLabel(
            self._aviso_frame,
            text=mensagem,
            font=tema.FONTE_TEXTO_NEGRITO,
            text_color=tema.ACENTO_TEXTO,
        )
        label.pack(
            padx=18,
            pady=12,
        )

        self._aviso_frame.place(
            relx=1.0,
            x=-25,
            y=20,
            anchor="ne",
        )
        self._aviso_frame.lift()

        self._aviso_after_id = self.after(
            duracao,
            self._fechar_aviso,
        )

    def _fechar_aviso(self):
        """Remove a notificação quando o prazo termina."""
        self._aviso_after_id = None

        if (
            self._aviso_frame is not None
            and self._aviso_frame.winfo_exists()
        ):
            self._aviso_frame.destroy()

        self._aviso_frame = None


    def copiar_senha_temporariamente(self, senha):
        """Copia por ação explícita; o controle permanece ativo depois do logout."""
        if self._clipboard.copiar(senha):
            self.mostrar_aviso("Senha copiada. Limpeza agendada para 30 s.")
            return True
        self.mostrar_aviso("Não foi possível copiar a senha. Tente novamente.")
        return False

    def _limpar_clipboard_sensivel(self):
        """Solicita a limpeza preservando o prazo das tentativas da janela."""
        self._clipboard.solicitar_limpeza()


    def _ativar_controle_inatividade(self):
        """Observa teclado, cliques e rolagem para renovar o prazo da sessão."""
        raiz = self.winfo_toplevel()

        for evento in (
            "<KeyPress>",
            "<ButtonPress>",
            "<MouseWheel>",
        ):
            bind_id = raiz.bind(
                evento,
                self._registrar_atividade,
                add="+",
            )
            self._bindings_atividade.append(
                (evento, bind_id)
            )

        self._reiniciar_inatividade()

    def _registrar_atividade(self, _evento=None):
        """Renova o prazo de bloqueio quando o usuário interage com o aplicativo."""
        self._reiniciar_inatividade()

    def _reiniciar_inatividade(self):
        """Substitui o temporizador anterior por um novo prazo de cinco minutos."""
        if self._inatividade_after_id is not None:
            try:
                self.after_cancel(
                    self._inatividade_after_id
                )
            except Exception:
                pass

        self._inatividade_after_id = self.after(
            SEGUNDOS_INATIVIDADE * 1000,
            self._bloquear_por_inatividade,
        )

    def _bloquear_por_inatividade(self):
        """Encerra a sessão ao atingir o tempo sem atividade."""
        self._inatividade_after_id = None
        self.ao_logout()


    def mostrar_painel(self):
        """Abre a lista atualizada e restaura a busca ao retornar do detalhe."""
        if not self._pode_trocar_tela():
            return

        self._limpar_conteudo()
        self._marcar_navegacao("painel")

        painel = TelaPainel(
            self.conteudo,
            self.sessao,
            self.mostrar_nova_credencial,
            self.mostrar_credencial,
            self.copiar_senha_temporariamente,
            termo_busca=self._termo_busca_painel,
        )
        painel.grid(
            row=0,
            column=0,
            sticky="nsew",
        )
        self.tela_atual = painel
        self._termo_busca_painel = ""

    def mostrar_nova_credencial(self):
        """Confirma a saída da tela atual e abre um formulário vazio."""
        if not self._pode_trocar_tela():
            return

        self._termo_busca_painel = ""
        self._mostrar_formulario(self._credencial_adicionada, self.mostrar_painel)

    def _mostrar_formulario(self, ao_salvar, ao_cancelar, *, credencial=None):
        """Usa os mesmos campos e ações para uma credencial nova ou existente."""
        self._limpar_conteudo()
        self._marcar_navegacao("nova" if credencial is None else "painel")

        tela = TelaNovaCredencial(
            self.conteudo,
            self.sessao,
            ao_salvar,
            ao_cancelar,
            self.copiar_senha_temporariamente,
            credencial=credencial,
        )
        tela.grid(
            row=0,
            column=0,
            sticky="nsew",
        )
        self.tela_atual = tela

    def _credencial_adicionada(self):
        """Retorna à lista após salvar e informa que a credencial foi adicionada."""
        self.mostrar_painel()
        self.mostrar_aviso(
            "Credencial adicionada."
        )

    def mostrar_credencial(
        self,
        id_credencial,
    ):
        """Abre os detalhes do registro selecionado."""
        if not self._pode_trocar_tela():
            return

        if isinstance(self.tela_atual, TelaPainel):
            self._termo_busca_painel = self.tela_atual.campo_busca.get()
        self._abrir_detalhe(id_credencial)

    def _abrir_detalhe(self, id_credencial):
        """Monta o detalhe após navegar, cancelar ou salvar a edição."""
        self._limpar_conteudo()
        self._marcar_navegacao("painel")

        tela = TelaDetalheCredencial(
            self.conteudo,
            self.sessao,
            id_credencial,
            self.mostrar_painel,
            self.mostrar_aviso,
            self.copiar_senha_temporariamente,
            ao_editar=self._editar_credencial,
        )
        tela.grid(
            row=0,
            column=0,
            sticky="nsew",
        )
        self.tela_atual = tela

    def _editar_credencial(self, credencial):
        """Pré-preenche o formulário com a versão lida pelo detalhe."""
        id_credencial = credencial["id"]
        self._mostrar_formulario(
            lambda: self._credencial_editada(id_credencial),
            lambda: self._abrir_detalhe(id_credencial),
            credencial=credencial,
        )

    def _credencial_editada(self, id_credencial):
        self._abrir_detalhe(id_credencial)
        self.mostrar_aviso("Credencial alterada.")

    def _solicitar_logout(self):
        """Confirma alterações pendentes e bloqueia o cofre por solicitação do usuário."""
        if not self._pode_trocar_tela():
            return

        self.ao_logout()


    def confirmar_fechamento(self):
        """Permite à janela consultar se existem alterações que precisam de confirmação."""
        return self._pode_trocar_tela()


    def destroy(self):
        """Cancela os avisos e o bloqueio, limpa o clipboard e remove os eventos da sessão."""
        if self._aviso_after_id is not None:
            self.after_cancel(self._aviso_after_id)
            self._aviso_after_id = None
        if self._inatividade_after_id is not None:
            try:
                self.after_cancel(
                    self._inatividade_after_id
                )
            except Exception:
                pass
            self._inatividade_after_id = None

        self._limpar_clipboard_sensivel()

        try:
            raiz = self.winfo_toplevel()
            for evento, bind_id in self._bindings_atividade:
                if bind_id:
                    raiz.unbind(evento, bind_id)
        except Exception:
            pass

        self._bindings_atividade.clear()

        super().destroy()
