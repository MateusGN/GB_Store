"""Janela principal com barra lateral de navegação."""

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .. import db, paths
from .icones import icone
from .pagina_clientes import PaginaClientes
from .pagina_componentes import PaginaComponentes
from .pagina_config import PaginaConfig
from .pagina_estatisticas import PaginaEstatisticas
from .pagina_inicio import PaginaInicio
from .pagina_os import PaginaOS
from .pagina_produtos import PaginaProdutos
from .pagina_vendas import PaginaVendas
from .widgets import rotulo

PAGINAS = [
    ("inicio", "Início", "inicio", PaginaInicio),
    ("os", "Ordens de serviço", "os", PaginaOS),
    ("vendas", "Ordens de venda", "venda", PaginaVendas),
    ("produtos", "Produtos", "produto", PaginaProdutos),
    ("componentes", "Componentes / peças", "componente", PaginaComponentes),
    ("clientes", "Clientes", "clientes", PaginaClientes),
    ("estatisticas", "Estatísticas", "grafico", PaginaEstatisticas),
    ("config", "Configurações", "config", PaginaConfig),
]


class Carregando(QWidget):
    """Camada semitransparente com "Carregando..." mostrada por cima do conteúdo enquanto a página atualiza."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet("background: rgba(244, 244, 245, 200);")
        lay = QVBoxLayout(self)
        caixa = QFrame()
        caixa.setObjectName("cartao")
        caixa.setStyleSheet("QFrame#cartao { background: white; border: 1px solid #e4e4e7; border-radius: 14px; }")
        cl = QVBoxLayout(caixa)
        cl.setContentsMargins(28, 18, 28, 18)
        self.texto = QLabel("Carregando...")
        self.texto.setAlignment(Qt.AlignCenter)
        self.texto.setStyleSheet("background: transparent; font-size: 11pt; font-weight: 600; color: #18181b;")
        cl.addWidget(self.texto)
        lay.addStretch()
        lay.addWidget(caixa, 0, Qt.AlignCenter)
        lay.addStretch()
        self.hide()

    def mostrar(self, texto="Carregando..."):
        self.texto.setText(texto)
        self.setGeometry(self.parentWidget().rect())
        self.raise_()
        self.show()
        self.repaint()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        QApplication.processEvents()

    def esconder(self):
        self.hide()
        QApplication.restoreOverrideCursor()


class JanelaPrincipal(QMainWindow):
    def __init__(self, banco: db.Banco):
        super().__init__()
        self.banco = banco
        self.setWindowTitle("CBR Motores — Estoque e Ordens de Serviço")
        arq_icone = paths.ASSETS / "icone.ico"
        if arq_icone.exists():
            self.setWindowIcon(QIcon(str(arq_icone)))
        self.resize(1360, 820)
        self.setMinimumSize(1100, 680)

        central = QWidget()
        h = QHBoxLayout(central)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)

        lateral = QFrame()
        lateral.setObjectName("lateral")
        lateral.setFixedWidth(240)
        lv = QVBoxLayout(lateral)
        lv.setContentsMargins(14, 22, 14, 18)
        lv.setSpacing(4)
        self.logo = QLabel()
        self.logo.setAlignment(Qt.AlignCenter)
        lv.addWidget(self.logo)
        self.marca = rotulo("", "marca")
        self.marca.setAlignment(Qt.AlignCenter)
        self.marca.setStyleSheet("color: white; font-size: 14pt; font-weight: 700;")
        self.marca.setWordWrap(True)
        lv.addWidget(self.marca)
        sub = rotulo("Estoque · Oficina · Orçamentos", "marcaSub")
        sub.setAlignment(Qt.AlignCenter)
        lv.addWidget(sub)
        lv.addSpacing(22)

        self.pilha = QStackedWidget()
        self.pilha.setObjectName("conteudo")
        self.paginas = {}
        self.botoes = {}
        grupo = QButtonGroup(self)
        for chave, texto, nome_icone, classe in PAGINAS:
            pagina = classe(banco, self)
            pagina.setObjectName("conteudo")
            self.paginas[chave] = pagina
            self.pilha.addWidget(pagina)
            b = QPushButton("  " + texto)
            b.setObjectName("nav")
            b.setIcon(icone(nome_icone, "#a1a1aa", "#ffffff"))
            b.setIconSize(QSize(19, 19))
            b.setCheckable(True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, c=chave: self.ir_para(c))
            grupo.addButton(b)
            self.botoes[chave] = b
            if chave == "config":
                lv.addStretch()
            lv.addWidget(b)
        rod = rotulo("Dados salvos neste computador", "marcaSub")
        rod.setStyleSheet("color:#64748b; font-size:8pt;")
        lv.addWidget(rod)

        h.addWidget(lateral)
        h.addWidget(self.pilha, 1)
        self.setCentralWidget(central)
        self.carregando = Carregando(self.pilha)
        self.atualizar_marca()
        self.ir_para("inicio")

    def atualizar_marca(self):
        cfg = self.banco.config()
        nome = (cfg.get("loja_nome") or "CBR Motores").strip()
        self.marca.setText("CBR Motores" if nome.upper() == "CBR MOTORES" else nome)
        pix = QPixmap(str(paths.logo_empresa(cfg.get("loja_logo", ""))))
        if not pix.isNull():
            dpr = self.devicePixelRatioF() or 1
            pix = pix.scaled(int(200 * dpr), int(110 * dpr), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            pix.setDevicePixelRatio(dpr)
            self.logo.setPixmap(pix)

    def ir_para(self, chave, acao=None):
        self.botoes[chave].setChecked(True)
        pagina = self.paginas[chave]
        visivel = self.isVisible()
        if visivel:
            self.carregando.mostrar()
        try:
            pagina.atualizar()
            self.pilha.setCurrentWidget(pagina)
        finally:
            if visivel:
                self.carregando.esconder()
        if acao and hasattr(pagina, acao):
            getattr(pagina, acao)()

    def nova_os(self, cliente_id=None):
        self.ir_para("os")
        self.paginas["os"].nova(cliente_id=cliente_id)

    def nova_venda(self, cliente_id=None):
        self.ir_para("vendas")
        self.paginas["vendas"].nova(cliente_id=cliente_id)

    def editar_os(self, oid):
        self.paginas["os"].editar(oid=oid)
        self.pilha.currentWidget().atualizar()
