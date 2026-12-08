"""Inicializador do executável: busca a versão mais nova no GitHub e abre o programa.

O .exe leva o Python e as bibliotecas. O código do programa (main.py, gestor/ e assets/) é baixado da branch main
e guardado em %LOCALAPPDATA%\\GestorDeEstoque, por isso o computador não precisa de Git nem de Python.
Qualquer falha na atualização abre a última versão que funcionou. Os dados da loja nunca são tocados aqui.
"""
import importlib
import io
import json
import os
import re
import shutil
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path, PurePosixPath

from PySide6.QtCore import QEventLoop, Qt, QTimer
from PySide6.QtGui import QFont, QIcon, QPixmap
from PySide6.QtWidgets import QApplication, QLabel, QMessageBox, QProgressBar, QPushButton, QVBoxLayout, QWidget

REPOSITORIO = "MateusGN/GB_Store"
BRANCH = "main"
PARTES = ("main.py", "gestor", "assets")
LIMITE_TOTAL = 90  # segundos até desistir e abrir a versão instalada

PASTA = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "GestorDeEstoque"
VERSOES = PASTA / "versoes"
ESTADO = PASTA / "estado.json"
EMBUTIDA = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "codigo"


def registrar(texto):
    try:
        PASTA.mkdir(parents=True, exist_ok=True)
        with (PASTA / "atualizacao.log").open("a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {texto}\n")
    except OSError:
        pass


# ------------------------------------------------------------ versões locais
def ler_estado() -> dict:
    """{'atual': sha, 'anterior': sha, 'ruim': sha}; vazio se ainda não houve atualização."""
    try:
        estado = json.loads(ESTADO.read_text(encoding="utf-8"))
        return estado if isinstance(estado, dict) else {}
    except (OSError, ValueError):
        return {}


def gravar_estado(estado: dict):
    PASTA.mkdir(parents=True, exist_ok=True)
    tmp = ESTADO.with_suffix(".tmp")
    tmp.write_text(json.dumps(estado), encoding="utf-8")
    os.replace(tmp, ESTADO)


def versao_embutida() -> str:
    try:
        return (EMBUTIDA / "versao.txt").read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def versoes_para_abrir() -> list:
    """Lista de (sha, pasta) na ordem em que devem ser tentadas. A última é a que veio dentro do .exe."""
    estado = ler_estado()
    lista = []
    for chave in ("atual", "anterior"):
        sha = estado.get(chave)
        if sha and sha != estado.get("ruim") and (VERSOES / sha / "main.py").exists():
            lista.append((sha, VERSOES / sha))
    lista.append((versao_embutida(), EMBUTIDA))
    return lista


# --------------------------------------------------------------- atualização
def _baixar(url, limite) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "GestorDeEstoque"})
    with urllib.request.urlopen(req, timeout=limite) as r:
        return r.read()


def versao_no_github() -> str:
    """Último commit da branch. Usa o mesmo endereço do git pull, porque a API do GitHub tem limite por IP."""
    refs = _baixar(f"https://github.com/{REPOSITORIO}.git/info/refs?service=git-upload-pack", 8)
    achado = re.search(rb"([0-9a-f]{40}) refs/heads/" + re.escape(BRANCH.encode()) + rb"\n", refs)
    if not achado:
        raise ValueError("resposta inesperada do GitHub")
    return achado.group(1).decode("ascii")


def _extrair(conteudo: bytes, destino: Path):
    with zipfile.ZipFile(io.BytesIO(conteudo)) as z:
        for info in z.infolist():
            partes = PurePosixPath(info.filename).parts[1:]  # tira a pasta raiz do zip do GitHub
            if info.is_dir() or not partes or partes[0] not in PARTES:
                continue
            if any(p == ".." or ":" in p or "\\" in p for p in partes):
                raise ValueError(f"caminho inválido no pacote: {info.filename}")
            alvo = destino.joinpath(*partes)
            alvo.parent.mkdir(parents=True, exist_ok=True)
            alvo.write_bytes(z.read(info))


def _conferir(pasta: Path):
    """Recusa um pacote incompleto ou com erro de sintaxe."""
    for obrigatorio in ("main.py", "gestor/__init__.py", "assets"):
        if not (pasta / obrigatorio).exists():
            raise ValueError(f"pacote incompleto: falta {obrigatorio}")
    for py in pasta.rglob("*.py"):
        compile(py.read_bytes(), str(py), "exec")


def atualizar(avisar) -> str:
    """Instala a versão mais nova, se houver. Retorna a mensagem final para a tela de abertura."""
    sha = versao_no_github()
    estado = ler_estado()
    if sha == versoes_para_abrir()[0][0]:
        return "O programa já está atualizado."
    if sha == estado.get("ruim"):
        return "Abrindo a última versão que funcionou..."
    avisar("Baixando a nova versão...")
    pacote = _baixar(f"https://codeload.github.com/{REPOSITORIO}/zip/{sha}", 20)
    avisar("Instalando a nova versão...")
    tmp = VERSOES / f"{sha}.tmp"
    final = VERSOES / sha
    shutil.rmtree(tmp, ignore_errors=True)
    try:
        _extrair(pacote, tmp)
        _conferir(tmp)
        shutil.rmtree(final, ignore_errors=True)
        os.replace(tmp, final)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    em_uso = versoes_para_abrir()[0]
    anterior = em_uso[0] if em_uso[1] != EMBUTIDA else None
    gravar_estado({"atual": sha, "anterior": anterior})
    for pasta in VERSOES.iterdir():
        if pasta.name not in (sha, anterior):
            shutil.rmtree(pasta, ignore_errors=True)
    registrar(f"atualizado para {sha}")
    return "Programa atualizado!"


def mensagem_de_falha(erro) -> str:
    if isinstance(erro, urllib.error.HTTPError):
        return "Não foi possível buscar atualizações agora. Abrindo o programa..."
    if isinstance(erro, (urllib.error.URLError, TimeoutError, ConnectionError)):
        return "Sem internet. Abrindo a versão instalada..."
    return "Não foi possível atualizar agora. Abrindo o programa..."


class TelaAbertura(QWidget):
    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setWindowTitle("CBR Motores")
        self.setFixedSize(420, 300)
        self.setObjectName("abertura")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet("""
            #abertura { background: #0b0b0c; }
            QLabel { color: #ffffff; }
            QProgressBar { background: #27272a; border: none; border-radius: 3px; }
            QProgressBar::chunk { background: #d8181f; border-radius: 3px; }
            QPushButton { color: #d4d4d8; background: transparent; border: none; padding: 6px; }
            QPushButton:hover { color: #ffffff; text-decoration: underline; }""")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(32, 26, 32, 16)
        lay.setSpacing(12)
        logo = QLabel(alignment=Qt.AlignCenter)
        pix = QPixmap(str(EMBUTIDA / "assets" / "logo_cbr_padrao.png"))
        if not pix.isNull():
            dpr = self.devicePixelRatioF() or 1
            pix = pix.scaled(int(220 * dpr), int(130 * dpr), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            pix.setDevicePixelRatio(dpr)
            logo.setPixmap(pix)
        self.texto = QLabel("Procurando atualizações...", alignment=Qt.AlignCenter)
        self.texto.setWordWrap(True)
        barra = QProgressBar()
        barra.setRange(0, 0)
        barra.setTextVisible(False)
        barra.setFixedHeight(6)
        self.pular = QPushButton("Abrir sem atualizar")
        self.pular.setCursor(Qt.PointingHandCursor)
        for w in (logo, self.texto, barra, self.pular):
            lay.addWidget(w)


def atualizar_com_tela(app):
    """Atualiza em segundo plano. Nunca impede o programa de abrir."""
    situacao = {"texto": "Procurando atualizações...", "fim": False}

    def trabalho():
        try:
            situacao["texto"] = atualizar(lambda t: situacao.update(texto=t))
        except Exception as e:  # noqa: BLE001
            registrar(f"falha ao atualizar: {e!r}")
            situacao["texto"] = mensagem_de_falha(e)
        situacao["fim"] = True

    app.setQuitOnLastWindowClosed(False)
    tela = TelaAbertura()
    laco = QEventLoop()
    tela.pular.clicked.connect(laco.quit)
    inicio = time.monotonic()
    relogio = QTimer()

    def conferir():
        tela.texto.setText(situacao["texto"])
        if situacao["fim"]:
            relogio.stop()
            tela.pular.hide()
            QTimer.singleShot(900, laco.quit)
        elif time.monotonic() - inicio > LIMITE_TOTAL:
            registrar("tempo esgotado na atualização")
            laco.quit()

    relogio.timeout.connect(conferir)
    relogio.start(100)
    tela.show()
    threading.Thread(target=trabalho, daemon=True).start()
    laco.exec()
    relogio.stop()
    tela.close()
    tela.deleteLater()
    app.processEvents()
    app.setQuitOnLastWindowClosed(True)


# ------------------------------------------------------------------ abertura
def _carregar(pasta: Path):
    for nome in [m for m in sys.modules if m == "main" or m == "gestor" or m.startswith("gestor.")]:
        del sys.modules[nome]
    importlib.invalidate_caches()
    sys.path.insert(0, str(pasta))
    try:
        importlib.import_module("main").main()  # só volta se falhar: main() termina com sys.exit
    finally:
        sys.path.remove(str(pasta))


def abrir_programa():
    """Abre a versão mais nova. Se ela não iniciar, volta para a anterior e, por último, para a do .exe."""
    original = ler_estado()
    gancho = sys.excepthook
    erro = None
    for sha, pasta in versoes_para_abrir():
        try:
            _carregar(pasta)
            return
        except Exception as e:  # noqa: BLE001
            erro = e
            sys.excepthook = gancho
            registrar(f"a versão {sha or 'embutida'} não abriu:\n{traceback.format_exc()}")
            if pasta != EMBUTIDA and sha == original.get("atual"):
                try:
                    gravar_estado({**original, "ruim": sha})
                except OSError:
                    pass
    # nenhuma abriu: o problema não é da versão nova, então ela não fica marcada
    if original:
        try:
            gravar_estado(original)
        except OSError:
            pass
    QMessageBox.critical(None, "CBR Motores", "Não foi possível abrir o programa.\n\n"
                         f"{erro}\n\nSeus dados continuam salvos. Envie o arquivo abaixo para o suporte:\n"
                         f"{PASTA / 'atualizacao.log'}")
    sys.exit(1)


if __name__ == "__main__":
    aplicativo = QApplication(sys.argv)
    aplicativo.setFont(QFont("Segoe UI", 10))
    aplicativo.setWindowIcon(QIcon(str(EMBUTIDA / "assets" / "icone.ico")))
    atualizar_com_tela(aplicativo)
    abrir_programa()
