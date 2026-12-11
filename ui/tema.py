"""Centraliza as cores, fontes, tamanhos e estilos usados pelas telas."""

from pathlib import Path
from tkinter import Label, PhotoImage

import customtkinter as ctk


RECURSOS = Path(__file__).resolve().parent.parent / "assets"


# Paleta: superfícies escuras e verde de destaque.
FUNDO = "#060907"
FUNDO_CONTEUDO = "#080D0A"
SIDEBAR = "#09100C"
PAINEL = "#0D1510"
PAINEL_ELEVADO = "#111C15"
PAINEL_SUAVE = "#0A110D"

BORDA = "#1B3324"
BORDA_FORTE = "#2C6840"
BORDA_FOCO = "#61D96C"

ACENTO = "#7CFF72"
ACENTO_HOVER = "#5FE766"
ACENTO_ESCURO = "#173A22"
ACENTO_APAGADO = "#66CD76"
ACENTO_TEXTO = "#B8FFC0"

TEXTO = "#EAF5EC"
TEXTO_SECUNDARIO = "#B6C8BB"
TEXTO_APAGADO = "#8FA597"
TEXTO_SOBRE_ACENTO = "#071008"

SUCESSO = "#72E68A"
SUCESSO_FUNDO = "#102C1A"
ATENCAO = "#E8C66A"
ATENCAO_FUNDO = "#302916"
BORDA_ATENCAO = "#665629"
PERIGO = "#FF676F"
PERIGO_HOVER = "#E95760"
PERIGO_FUNDO = "#35181C"
INFO = "#7FD9C8"


# Tamanhos e espaçamentos compartilhados pelas telas.
RAIO_CARD = 12
RAIO_CONTROLE = 8
RAIO_PEQUENO = 6
BORDA_PADRAO = 1

ALTURA_CAMPO = 44
ALTURA_BOTAO = 44
LARGURA_SIDEBAR = 194

MARGEM_TELA = 22
MARGEM_CARD = 24
ESPACO = 10
ESPACO_GRANDE = 18


# Fontes e hierarquia dos textos.
FONTE_INTERFACE = "Segoe UI"
FONTE_INTERFACE_SEMIBOLD = "Segoe UI Semibold"
FONTE_MONO = "Consolas"

FONTE_MICRO = (FONTE_MONO, 12)
FONTE_MICRO_NEGRITO = (FONTE_MONO, 12, "bold")
FONTE_TITULO = (FONTE_INTERFACE_SEMIBOLD, 30)
FONTE_SUBTITULO = (FONTE_INTERFACE, 15)
FONTE_SECAO = (FONTE_INTERFACE_SEMIBOLD, 16)
FONTE_TEXTO = (FONTE_INTERFACE, 15)
FONTE_TEXTO_NEGRITO = (FONTE_INTERFACE_SEMIBOLD, 15)
FONTE_DESTAQUE = (FONTE_INTERFACE_SEMIBOLD, 18)
FONTE_NUMERO = (FONTE_MONO, 26, "bold")


CARD = {
    "fg_color": PAINEL,
    "corner_radius": RAIO_CARD,
    "border_width": BORDA_PADRAO,
    "border_color": BORDA,
}

CARD_ELEVADO = {
    "fg_color": PAINEL_ELEVADO,
    "corner_radius": RAIO_CARD,
    "border_width": BORDA_PADRAO,
    "border_color": BORDA,
}

SCROLL = {
    "fg_color": PAINEL,
    "corner_radius": RAIO_CARD,
    "border_width": BORDA_PADRAO,
    "border_color": BORDA,
    "scrollbar_fg_color": PAINEL,
    "scrollbar_button_color": BORDA_FORTE,
    "scrollbar_button_hover_color": ACENTO_APAGADO,
}

CAMPO = {
    "height": ALTURA_CAMPO,
    "fg_color": PAINEL_SUAVE,
    "border_color": BORDA_FORTE,
    "text_color": TEXTO,
    "placeholder_text_color": TEXTO_APAGADO,
    "corner_radius": RAIO_CONTROLE,
    "border_width": 1,
    "font": FONTE_TEXTO,
}

BOTAO_PRIMARIO = {
    "height": ALTURA_BOTAO,
    "fg_color": ACENTO,
    "hover_color": ACENTO_HOVER,
    "text_color": TEXTO_SOBRE_ACENTO,
    "corner_radius": RAIO_CONTROLE,
    "border_width": 1,
    "border_color": ACENTO,
    "font": FONTE_TEXTO_NEGRITO,
}

BOTAO_SECUNDARIO = {
    "height": ALTURA_BOTAO,
    "fg_color": ACENTO_ESCURO,
    "hover_color": "#214B2D",
    "text_color": ACENTO_TEXTO,
    "corner_radius": RAIO_CONTROLE,
    "border_width": 1,
    "border_color": BORDA_FORTE,
    "font": FONTE_TEXTO_NEGRITO,
}

BOTAO_FANTASMA = {
    "height": ALTURA_BOTAO,
    "fg_color": "transparent",
    "hover_color": ACENTO_ESCURO,
    "text_color": TEXTO_SECUNDARIO,
    "corner_radius": RAIO_CONTROLE,
    "border_width": 1,
    "border_color": BORDA,
    "font": FONTE_TEXTO_NEGRITO,
}

BOTAO_PERIGO = {
    "height": ALTURA_BOTAO,
    "fg_color": PERIGO_FUNDO,
    "hover_color": "#482027",
    "text_color": PERIGO,
    "corner_radius": RAIO_CONTROLE,
    "border_width": 1,
    "border_color": "#6B2C34",
    "font": FONTE_TEXTO_NEGRITO,
}

PROGRESSO = {
    "height": 8,
    "fg_color": "#142018",
    "progress_color": ACENTO,
    "corner_radius": 4,
}

CHECKBOX = {
    "fg_color": ACENTO,
    "hover_color": ACENTO_HOVER,
    "border_color": BORDA_FORTE,
    "checkmark_color": TEXTO_SOBRE_ACENTO,
    "text_color": TEXTO_SECUNDARIO,
    "font": FONTE_TEXTO,
    "corner_radius": 5,
}

OPTION_MENU = {
    "height": 38,
    "fg_color": PAINEL_SUAVE,
    "button_color": ACENTO_ESCURO,
    "button_hover_color": "#214B2D",
    "dropdown_fg_color": PAINEL_ELEVADO,
    "dropdown_hover_color": ACENTO_ESCURO,
    "text_color": TEXTO,
    "dropdown_text_color": TEXTO,
    "font": FONTE_TEXTO,
    "dropdown_font": FONTE_TEXTO,
}


def configurar_customtkinter():
    """Ativa o modo escuro usado pelo tema do Cifra."""
    ctk.set_appearance_mode("dark")


def rotulo_logo(master, fundo):
    """Mostra a marca CIFRA 6B sobre o fundo da tela."""
    imagem = PhotoImage(master=master, file=RECURSOS / "cifra.png")
    rotulo = Label(master, image=imagem, background=fundo, borderwidth=0, highlightthickness=0)
    rotulo.imagem = imagem
    return rotulo


def cor_forca(nivel):
    """Escolhe a cor correspondente à classificação da senha."""
    if nivel == "forte":
        return SUCESSO
    if nivel == "media":
        return ATENCAO
    return PERIGO


def cor_hibp(ocorrencias):
    """Escolhe a cor para resultado ausente, sem ocorrência ou com vazamento."""
    if ocorrencias is None:
        return ATENCAO
    if ocorrencias == 0:
        return SUCESSO
    return PERIGO


def estilo_nav(ativo=False):
    """Devolve as cores do botão conforme ele esteja selecionado ou não."""
    if ativo:
        return {
            "fg_color": ACENTO_ESCURO,
            "hover_color": "#214B2D",
            "text_color": ACENTO_TEXTO,
            "border_width": 1,
            "border_color": BORDA_FORTE,
        }

    return {
        "fg_color": "transparent",
        "hover_color": PAINEL_ELEVADO,
        "text_color": TEXTO_SECUNDARIO,
        "border_width": 1,
        "border_color": SIDEBAR,
    }


def vincular_foco(campo):
    """Destaca a borda quando um campo recebe foco e restaura a cor ao sair."""
    campo.bind(
        "<FocusIn>",
        lambda _evento: campo.configure(border_color=BORDA_FOCO),
        add="+",
    )
    campo.bind(
        "<FocusOut>",
        lambda _evento: campo.configure(border_color=BORDA_FORTE),
        add="+",
    )
