"""Componentes visuais reutilizáveis."""
from pathlib import Path

from PySide6.QtCore import QDate, QRectF, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QBrush, QColor, QDesktopServices, QFont, QPainter, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDateEdit, QDialog, QDoubleSpinBox, QFrame,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton,
                               QScrollArea, QStyle, QStyledItemDelegate, QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget, QCompleter)

from . import theme
from .icones import icone as _icone, pixmap as _pixmap

COR_ICONE_BOTAO = {"primario": "#ffffff", "sucesso": "#ffffff", "perigo": theme.PERIGO}

DATA_VAZIA = QDate(2000, 1, 1)


# ------------------------------------------------------------- formatação
def moeda(v) -> str:
    s = f"{float(v or 0):,.2f}"
    return "R$ " + s.replace(",", "X").replace(".", ",").replace("X", ".")


def numero(v) -> str:
    v = float(v or 0)
    return str(int(v)) if v.is_integer() else f"{v:.2f}".replace(".", ",")


def para_float(texto) -> float:
    t = str(texto or "").replace("R$", "").strip()
    if "," in t:
        t = t.replace(".", "").replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return 0.0


def data_br(iso) -> str:
    if not iso:
        return ""
    d = QDate.fromString(iso[:10], "yyyy-MM-dd")
    return d.toString("dd/MM/yyyy") if d.isValid() else iso


# --------------------------------------------------------------- mensagens
def confirmar(parent, titulo, texto) -> bool:
    caixa = QMessageBox(parent)
    caixa.setIcon(QMessageBox.Question)
    caixa.setWindowTitle(titulo)
    caixa.setText(texto)
    sim = caixa.addButton("Sim", QMessageBox.YesRole)
    caixa.addButton("Não", QMessageBox.NoRole)
    caixa.exec()
    return caixa.clickedButton() is sim


def aviso(parent, titulo, texto):
    caixa = QMessageBox(parent)
    caixa.setIcon(QMessageBox.Warning)
    caixa.setWindowTitle(titulo)
    caixa.setText(texto)
    caixa.addButton("OK", QMessageBox.AcceptRole)
    caixa.exec()


def info(parent, titulo, texto):
    caixa = QMessageBox(parent)
    caixa.setIcon(QMessageBox.Information)
    caixa.setWindowTitle(titulo)
    caixa.setText(texto)
    caixa.addButton("OK", QMessageBox.AcceptRole)
    caixa.exec()


def abrir_arquivo(caminho):
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(caminho)))


# ------------------------------------------------------------------ botões
def botao(texto, tipo="", dica="", ao_clicar=None, icone=None) -> QPushButton:
    b = QPushButton(texto)
    if tipo:
        b.setObjectName(tipo)
    if icone:
        b.setText(" " + texto)
        b.setIcon(_icone(icone, COR_ICONE_BOTAO.get(tipo, theme.TEXTO)))
        b.setIconSize(QSize(17, 17))
    if dica:
        b.setToolTip(dica)
    b.setCursor(Qt.PointingHandCursor)
    if ao_clicar:
        b.clicked.connect(ao_clicar)
    return b


def rotulo(texto, nome="") -> QLabel:
    l = QLabel(texto)
    if nome:
        l.setObjectName(nome)
    return l


def secao(texto, icone=None) -> QWidget:
    """Título de seção com ícone de linha opcional."""
    w = QWidget()
    w.setObjectName("transparente")
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(8)
    if icone:
        ic = QLabel()
        ic.setPixmap(_pixmap(icone, theme.PRIMARIA, 18))
        h.addWidget(ic)
    h.addWidget(rotulo(texto, "secao"))
    h.addStretch()
    return w


def divisor(*widgets, fatores=(3, 1)):
    """Splitter horizontal com espaço visível entre os painéis."""
    from PySide6.QtWidgets import QSplitter
    sp = QSplitter(Qt.Horizontal)
    sp.setHandleWidth(18)
    sp.setChildrenCollapsible(False)
    for w in widgets:
        sp.addWidget(w)
    for i, f in enumerate(fatores):
        sp.setStretchFactor(i, f)
    return sp


def cabecalho(titulo, subtitulo="") -> QWidget:
    w = QWidget()
    w.setObjectName("transparente")
    lay = QVBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(2)
    lay.addWidget(rotulo(titulo, "titulo"))
    if subtitulo:
        lay.addWidget(rotulo(subtitulo, "subtitulo"))
    return w


def campo_busca(placeholder="Buscar...", ao_mudar=None) -> QLineEdit:
    e = QLineEdit()
    e.setObjectName("busca")
    e.setPlaceholderText(placeholder)
    e.addAction(_icone("busca", theme.SUAVE), QLineEdit.LeadingPosition)
    e.setClearButtonEnabled(True)
    if ao_mudar:
        e.textChanged.connect(ao_mudar)
    return e


def campo_moeda(maximo=9_999_999) -> QDoubleSpinBox:
    s = QDoubleSpinBox()
    s.setPrefix("R$ ")
    s.setDecimals(2)
    s.setMaximum(maximo)
    s.setAlignment(Qt.AlignRight)
    return s


def campo_qtd(decimais=0, maximo=999_999) -> QDoubleSpinBox:
    s = QDoubleSpinBox()
    s.setDecimals(decimais)
    s.setMaximum(maximo)
    s.setMinimum(-maximo)
    s.setAlignment(Qt.AlignRight)
    return s


def campo_data(opcional=False) -> QDateEdit:
    d = QDateEdit()
    d.setCalendarPopup(True)
    d.setDisplayFormat("dd/MM/yyyy")
    if opcional:
        d.setMinimumDate(DATA_VAZIA)
        d.setSpecialValueText("— sem data —")
        d.setDate(DATA_VAZIA)
    else:
        d.setDate(QDate.currentDate())
    return d


def data_iso(campo: QDateEdit):
    if campo.date() == DATA_VAZIA and campo.minimumDate() == DATA_VAZIA:
        return None
    return campo.date().toString("yyyy-MM-dd")


def definir_data(campo: QDateEdit, iso):
    if iso:
        d = QDate.fromString(iso[:10], "yyyy-MM-dd")
        if d.isValid():
            campo.setDate(d)
            return
    if campo.minimumDate() == DATA_VAZIA:
        campo.setDate(DATA_VAZIA)


def combo_editavel(itens, atual="") -> QComboBox:
    c = QComboBox()
    c.setEditable(True)
    c.addItems(itens)
    c.setInsertPolicy(QComboBox.NoInsert)
    c.completer().setCompletionMode(QCompleter.PopupCompletion)
    c.completer().setFilterMode(Qt.MatchContains)
    c.setCurrentText(atual or "")
    return c


# ------------------------------------------------------------------ cartões
class Cartao(QFrame):
    def __init__(self, parent=None, margem=16):
        super().__init__(parent)
        self.setObjectName("cartao")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(margem, margem, margem, margem)
        self.lay.setSpacing(10)


class CartaoResumo(QFrame):
    clicado = Signal()

    def __init__(self, icone, rotulo_txt, cor):
        super().__init__()
        self.setObjectName("cartaoResumo")
        self.setCursor(Qt.PointingHandCursor)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(18, 16, 18, 16)
        ic = QLabel()
        ic.setFixedSize(52, 52)
        ic.setAlignment(Qt.AlignCenter)
        ic.setPixmap(_pixmap(icone, cor, 26, 1.8))
        c = QColor(cor)
        ic.setStyleSheet(f"background: rgba({c.red()},{c.green()},{c.blue()},0.10); border-radius:14px;")
        lay.addWidget(ic, 0, Qt.AlignVCenter)
        col = QVBoxLayout()
        col.setSpacing(0)
        self.valor = rotulo("0", "resumoValor")
        col.addWidget(self.valor)
        col.addWidget(rotulo(rotulo_txt, "resumoRotulo"))
        lay.addLayout(col, 1)

    def definir(self, v):
        self.valor.setText(str(v))

    def mousePressEvent(self, e):
        self.clicado.emit()
        super().mousePressEvent(e)


# ------------------------------------------------------------------ tabela
class Tabela(QTableWidget):
    """Tabela somente leitura com seleção por linha e id guardado na 1ª coluna."""

    def __init__(self, colunas, esticar=1, parent=None):
        super().__init__(0, len(colunas), parent)
        self.setHorizontalHeaderLabels(colunas)
        self.verticalHeader().setVisible(False)
        self.verticalHeader().setDefaultSectionSize(40)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setAlternatingRowColors(True)
        self.setShowGrid(False)
        self.setWordWrap(False)
        self.setFocusPolicy(Qt.NoFocus)
        h = self.horizontalHeader()
        h.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        h.setHighlightSections(False)
        for i in range(len(colunas)):
            h.setSectionResizeMode(i, QHeaderView.ResizeToContents)
        if esticar is not None:
            h.setSectionResizeMode(esticar, QHeaderView.Stretch)

    def preencher(self, linhas, ids, alinhar_direita=(), cores=None):
        """linhas: lista de listas de textos; cores: dict {(linha, coluna): '#hex'}."""
        self.setSortingEnabled(False)
        self.setRowCount(len(linhas))
        for r, (linha, id_) in enumerate(zip(linhas, ids)):
            for c, valor in enumerate(linha):
                it = QTableWidgetItem("" if valor is None else str(valor))
                if c == 0:
                    it.setData(Qt.UserRole, id_)
                if c in alinhar_direita:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                if cores and (r, c) in cores:
                    it.setForeground(QBrush(QColor(cores[(r, c)])))
                    f = it.font()
                    f.setBold(True)
                    it.setFont(f)
                self.setItem(r, c, it)

    def id_selecionado(self):
        r = self.currentRow()
        if r < 0 or not self.selectionModel().hasSelection():
            return None
        it = self.item(r, 0)
        return it.data(Qt.UserRole) if it else None

    def selecionar_id(self, id_):
        for r in range(self.rowCount()):
            it = self.item(r, 0)
            if it and it.data(Qt.UserRole) == id_:
                self.selectRow(r)
                return


class StatusDelegate(QStyledItemDelegate):
    """Desenha o status como uma etiqueta colorida arredondada."""

    def __init__(self, cores: dict, parent=None):
        super().__init__(parent)
        self.cores = cores

    def paint(self, painter: QPainter, option, index):
        texto = index.data() or ""
        cor = QColor(self.cores.get(texto, "#64748b"))
        # fundo da linha (seleção/alternância)
        if option.state & QStyle.State_Selected:
            painter.fillRect(option.rect, QColor(theme.PRIMARIA_CLARA))
        elif index.row() % 2:
            painter.fillRect(option.rect, QColor("#fafafa"))
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        f = QFont(option.font)
        f.setPointSizeF(9)
        f.setBold(True)
        painter.setFont(f)
        fm = painter.fontMetrics()
        w = fm.horizontalAdvance(texto) + 22
        h = 24
        r = QRectF(option.rect.x() + 6, option.rect.center().y() - h / 2 + 1, w, h)
        fundo = QColor(cor)
        fundo.setAlpha(36)
        painter.setPen(Qt.NoPen)
        painter.setBrush(fundo)
        painter.drawRoundedRect(r, 12, 12)
        painter.setPen(cor.darker(115))
        painter.drawText(r, Qt.AlignCenter, texto)
        painter.restore()

    def sizeHint(self, option, index):
        s = super().sizeHint(option, index)
        return QSize(s.width() + 30, max(s.height(), 34))


def etiqueta_status(texto, cor) -> QLabel:
    l = QLabel(texto)
    c = QColor(cor)
    l.setStyleSheet(f"background: rgba({c.red()},{c.green()},{c.blue()},0.15); color:{c.darker(115).name()};"
                    f"border-radius: 11px; padding: 3px 12px; font-weight: 700;")
    return l


# ---------------------------------------------------------------- imagens
def miniatura(caminho, tamanho=160) -> QPixmap:
    p = QPixmap(str(caminho))
    if p.isNull():
        return QPixmap()
    return p.scaled(tamanho, tamanho, Qt.KeepAspectRatio, Qt.SmoothTransformation)


class ImagemLabel(QLabel):
    """Mostra uma imagem ajustada ao tamanho; clicar abre em tamanho grande."""
    clicado = Signal()

    def __init__(self, altura=220, texto_vazio="Sem foto"):
        super().__init__()
        self._pix = QPixmap()
        self.texto_vazio = texto_vazio
        self.setMinimumHeight(altura)
        self.setAlignment(Qt.AlignCenter)
        self.setStyleSheet("background:#f8fafc; border:1px dashed #cbd5e1; border-radius:12px; color:#94a3b8;")
        self.setText(texto_vazio)

    def definir(self, caminho):
        self._pix = QPixmap(str(caminho)) if caminho else QPixmap()
        self.setCursor(Qt.PointingHandCursor if not self._pix.isNull() else Qt.ArrowCursor)
        self._atualizar()

    def _atualizar(self):
        if self._pix.isNull():
            self.setPixmap(QPixmap())
            self.setText(self.texto_vazio)
        else:
            self.setPixmap(self._pix.scaled(self.width() - 12, self.height() - 12, Qt.KeepAspectRatio,
                                            Qt.SmoothTransformation))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if not self._pix.isNull():
            self._atualizar()

    def mousePressEvent(self, e):
        if not self._pix.isNull():
            self.clicado.emit()


class VisualizadorImagem(QDialog):
    """Janela para ver fotos e fichas explodidas com zoom."""

    def __init__(self, caminho, titulo="Visualizar imagem", parent=None):
        super().__init__(parent)
        self.setWindowTitle(titulo)
        self.resize(1000, 750)
        self.original = QPixmap(str(caminho))
        self.caminho = caminho
        self.zoom = 1.0
        lay = QVBoxLayout(self)
        barra = QHBoxLayout()
        barra.addWidget(rotulo(titulo, "secao"))
        barra.addStretch()
        barra.addWidget(botao("Diminuir", ao_clicar=lambda: self._zoom(0.8)))
        barra.addWidget(botao("Aumentar", icone="mais", ao_clicar=lambda: self._zoom(1.25)))
        barra.addWidget(botao("Ajustar à janela", ao_clicar=self._ajustar))
        barra.addWidget(botao("Abrir no Windows", icone="pasta", ao_clicar=lambda: abrir_arquivo(self.caminho)))
        lay.addLayout(barra)
        self.area = QScrollArea()
        self.area.setAlignment(Qt.AlignCenter)
        self.area.setStyleSheet("QScrollArea { background: #18181b; border-radius: 10px; }")
        self.img = QLabel()
        self.img.setAlignment(Qt.AlignCenter)
        self.img.setStyleSheet("background: transparent;")
        self.area.setWidget(self.img)
        lay.addWidget(self.area, 1)
        lay.addWidget(rotulo("Dica: segure Ctrl e use a rodinha do mouse para dar zoom.", "suave"))

    def showEvent(self, e):
        super().showEvent(e)
        self._ajustar()

    def _ajustar(self):
        if self.original.isNull():
            return
        vw, vh = self.area.viewport().width() - 10, self.area.viewport().height() - 10
        self.zoom = min(vw / self.original.width(), vh / self.original.height(), 1.0)
        self._render()

    def _zoom(self, f):
        self.zoom = max(0.05, min(self.zoom * f, 8))
        self._render()

    def _render(self):
        if self.original.isNull():
            return
        p = self.original.scaled(int(self.original.width() * self.zoom), int(self.original.height() * self.zoom),
                                 Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.img.setPixmap(p)
        self.img.resize(p.size())

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            self._zoom(1.15 if e.angleDelta().y() > 0 else 1 / 1.15)
        else:
            super().wheelEvent(e)


EXT_IMAGEM = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp"}


def eh_imagem(caminho) -> bool:
    return Path(str(caminho)).suffix.lower() in EXT_IMAGEM


def ver_arquivo(caminho, titulo, parent=None):
    """Abre imagens no visualizador interno e os demais (PDF) no programa padrão."""
    if not Path(caminho).exists():
        aviso(parent, "Arquivo não encontrado", f"O arquivo não foi encontrado:\n{caminho}")
        return
    if eh_imagem(caminho):
        VisualizadorImagem(caminho, titulo, parent).exec()
    else:
        abrir_arquivo(caminho)


def linha(*widgets, espaco=8, esticar_fim=False) -> QHBoxLayout:
    h = QHBoxLayout()
    h.setSpacing(espaco)
    for w in widgets:
        if w is None:
            h.addStretch()
        elif isinstance(w, QHBoxLayout | QVBoxLayout):
            h.addLayout(w)
        else:
            h.addWidget(w)
    if esticar_fim:
        h.addStretch()
    return h
