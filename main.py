"""Gestor de Estoque e Ordens de Serviço — ponto de entrada."""
import sys
import traceback

from PySide6.QtCore import QLocale
from PySide6.QtGui import QFont, QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from gestor import paths
from gestor.db import Banco
from gestor.ui.janela import JanelaPrincipal
from gestor.ui.theme import QSS


def _erro_global(tipo, valor, tb):
    texto = "".join(traceback.format_exception(tipo, valor, tb))
    try:
        (paths.DADOS / "erros.log").open("a", encoding="utf-8").write(texto + "\n")
    except OSError:
        pass
    QMessageBox.critical(None, "Erro inesperado",
                         f"Ocorreu um erro:\n\n{valor}\n\nDetalhes foram salvos em erros.log na pasta de dados.")


def main():
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("GestorDeEstoque.App")
        except Exception:  # noqa: BLE001
            pass
    QLocale.setDefault(QLocale(QLocale.Portuguese, QLocale.Brazil))
    app = QApplication.instance() or QApplication(sys.argv)  # o iniciar.py já cria um
    app.setApplicationName("Gestor de Estoque")
    app.setFont(QFont("Segoe UI", 10))
    app.setStyle("Fusion")
    app.setStyleSheet(QSS)
    icone = paths.ASSETS / "icone.ico"
    if icone.exists():
        app.setWindowIcon(QIcon(str(icone)))
    sys.excepthook = _erro_global
    banco = Banco()
    janela = JanelaPrincipal(banco)
    janela.showMaximized()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
