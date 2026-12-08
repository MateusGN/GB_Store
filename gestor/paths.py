"""Caminhos usados pelo aplicativo (dados do usuário e arquivos do programa)."""
import os
import sys
from pathlib import Path


def pasta_programa() -> Path:
    """Pasta onde ficam os arquivos do programa (assets)."""
    if getattr(sys, "frozen", False):  # executável gerado pelo PyInstaller
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parent.parent


ASSETS = pasta_programa() / "assets"

# Pasta de dados: banco, fotos, fichas e PDFs gerados.
# Pode ser trocada pela variável de ambiente GESTOR_DADOS.
DADOS = Path(os.environ.get("GESTOR_DADOS") or (Path.home() / "Documents" / "GestorDeEstoque_Dados"))
BANCO = DADOS / "estoque.db"
FOTOS = DADOS / "fotos"
FICHAS = DADOS / "fichas_explodidas"
ORCAMENTOS = DADOS / "orcamentos"
LOGO = DADOS / "logo"


def garantir_pastas():
    for p in (DADOS, FOTOS, FICHAS, ORCAMENTOS, LOGO):
        p.mkdir(parents=True, exist_ok=True)


def logo_empresa(nome_config: str = "") -> Path:
    """Logo da empresa: o escolhido nas Configurações, senão logo_cbr.png na pasta do programa,
    senão o logo padrão incluído no aplicativo."""
    if nome_config and (LOGO / nome_config).exists():
        return LOGO / nome_config
    candidatos = [pasta_programa()]
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable).parent
        candidatos += [exe, exe.parent, exe.parent.parent]
    for pasta in candidatos:
        for nome in ("logo_cbr.png", "logo_cbr.jpg", "logo_cbr.jpeg"):
            if (pasta / nome).exists():
                return pasta / nome
    return ASSETS / "logo_cbr_padrao.png"
