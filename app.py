"""Inicia o Cifra com o tema visual e a janela principal."""

from ui import tema
from ui.janela import Cifra


def main():
    """Aplica o tema, cria a janela e mantém a interface recebendo eventos."""
    tema.configurar_customtkinter()

    app = Cifra()
    app.mainloop()


if __name__ == "__main__":
    main()
