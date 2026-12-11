# -*- mode: python ; coding: utf-8 -*-
# Gera dist\GestorDeEstoque. O código do programa vai como arquivo comum em _internal\codigo, porque o iniciar.py
# baixa e abre versões mais novas dele. As bibliotecas abaixo ficam dentro do .exe; se o programa passar a usar
# outra, acrescente aqui, gere o .exe de novo e copie a pasta para o computador da loja.
import subprocess
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

raiz = Path(SPECPATH)
CODIGO = ["main.py", "gestor", "assets"]


def git(*args):
    try:
        return subprocess.run(["git", *args], cwd=raiz, capture_output=True, text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


# versão do código que vai no .exe; vazia se houver mudança sem commit
versao = git("rev-parse", "HEAD") if git("status", "--porcelain", "--", *CODIGO) == "" else ""
Path(workpath).mkdir(parents=True, exist_ok=True)
arq_versao = Path(workpath) / "versao.txt"
arq_versao.write_text(versao or "", encoding="utf-8")

datas = [(str(arq_versao), "codigo"), (str(raiz / "main.py"), "codigo"), (str(raiz / "assets"), "codigo/assets")]
for py in (raiz / "gestor").rglob("*.py"):
    datas.append((str(py), str(Path("codigo") / py.parent.relative_to(raiz))))

bibliotecas = [
    "PySide6.QtCore", "PySide6.QtGui", "PySide6.QtWidgets", "PySide6.QtSvg", "PySide6.QtSvgWidgets",
    "PySide6.QtPrintSupport", "PySide6.QtPdf", "PySide6.QtPdfWidgets",
    *collect_submodules("reportlab"), "PIL.Image", "PIL.ImageDraw", "PIL.ImageFont", "PIL.ImageOps",
    # nota fiscal (NFS-e): certificado digital e XML assinado
    *collect_submodules("cryptography"), *collect_submodules("lxml"),
    # biblioteca padrão do Python que versões futuras podem usar
    "base64", "calendar", "collections", "concurrent.futures", "configparser", "contextlib", "copy", "csv", "ctypes",
    "dataclasses", "datetime", "decimal", "email.message", "enum", "fractions", "functools", "getpass", "glob",
    "gzip", "hashlib", "html", "itertools", "json", "locale", "logging.handlers", "math", "mimetypes", "operator", "pathlib",
    "platform", "queue", "random", "re", "secrets", "shutil", "smtplib", "sqlite3", "ssl", "statistics", "string",
    "subprocess", "tempfile", "textwrap", "threading", "time", "traceback", "typing", "unicodedata", "urllib.error", "urllib.parse",
    "urllib.request", "uuid", "webbrowser", "winreg", "xml.etree.ElementTree", "zipfile", "zoneinfo",
]

a = Analysis([str(raiz / "iniciar.py")], datas=datas, hiddenimports=bibliotecas)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="GestorDeEstoque", console=False, upx=False,
          icon=[str(raiz / "assets" / "icone.ico")])
coll = COLLECT(exe, a.binaries, a.datas, upx=False, name="GestorDeEstoque")
