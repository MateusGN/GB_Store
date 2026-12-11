"""Cores e folha de estilo (QSS) do aplicativo — identidade CBR Motores (vermelho, preto e branco)."""

from ..paths import ASSETS

SETA = (ASSETS / "seta.png").as_posix()

PRIMARIA = "#d71920"
PRIMARIA_ESCURA = "#b3141a"
PRIMARIA_CLARA = "#fdecec"
LATERAL = "#0b0b0c"
ESCURO = "#18181b"
FUNDO = "#f4f4f5"
CARTAO = "#ffffff"
TEXTO = "#18181b"
SUAVE = "#71717a"
BORDA = "#e4e4e7"
SUCESSO = "#16a34a"
PERIGO = "#d71920"
ALERTA = "#f59e0b"

QSS = f"""
* {{ font-family: "Segoe UI", "Inter", sans-serif; font-size: 10pt; color: {TEXTO}; }}
QMainWindow, QDialog {{ background: {FUNDO}; }}
QWidget#conteudo {{ background: {FUNDO}; }}
QWidget#transparente {{ background: transparent; }}

/* ---------- barra lateral ---------- */
QFrame#lateral {{ background: {LATERAL}; border: none; }}
QFrame#lateral QLabel {{ color: #a1a1aa; }}
QLabel#marca {{ color: white; font-size: 14pt; font-weight: 700; }}
QLabel#marcaSub {{ color: #a1a1aa; font-size: 8.5pt; }}
QPushButton#nav {{
    color: #d4d4d8; background: transparent; border: none; text-align: left;
    padding: 11px 14px; border-radius: 10px; font-size: 10.5pt;
}}
QPushButton#nav:hover {{ background: #1f1f23; color: white; }}
QPushButton#nav:checked {{ background: {PRIMARIA}; color: white; font-weight: 600; }}

/* ---------- títulos ---------- */
QLabel#titulo {{ font-size: 19pt; font-weight: 700; color: {TEXTO}; }}
QLabel#subtitulo {{ color: {SUAVE}; font-size: 10pt; }}
QLabel#secao {{ font-size: 11pt; font-weight: 700; color: {TEXTO}; }}
QLabel#suave {{ color: {SUAVE}; }}
QLabel#dica {{ color: #3f3f46; background: #f4f4f5; border: 1px solid {BORDA}; border-left: 3px solid {PRIMARIA};
    border-radius: 8px; padding: 8px 10px; }}
QLabel#chip {{ background: {PRIMARIA_CLARA}; color: {PRIMARIA_ESCURA}; border-radius: 9px; padding: 2px 10px;
    font-weight: 600; }}
QLabel#total {{ font-size: 17pt; font-weight: 700; color: {PRIMARIA}; }}

/* ---------- cartões ---------- */
QFrame#cartao, QFrame#cartaoResumo {{ background: {CARTAO}; border: 1px solid {BORDA}; border-radius: 14px; }}
QFrame#cartaoResumo:hover {{ border-color: #d4d4d8; }}
QLabel#resumoValor {{ font-size: 22pt; font-weight: 700; color: {TEXTO}; }}
QLabel#resumoRotulo {{ color: {SUAVE}; }}

/* ---------- quadro kanban ---------- */
QFrame#coluna {{ background: #ececee; border: 1px solid #e4e4e7; border-radius: 14px; }}
QFrame#coluna[alvo="true"] {{ background: {PRIMARIA_CLARA}; border: 2px dashed {PRIMARIA}; }}
QLabel#colunaTitulo {{ font-weight: 700; font-size: 10pt; }}
QLabel#colunaContagem {{ background: white; color: {SUAVE}; border-radius: 9px; padding: 1px 8px; font-weight: 600; }}
QFrame#cartaoOS {{ background: white; border: 1px solid {BORDA}; border-radius: 10px; }}
QFrame#cartaoOS:hover {{ border-color: #a1a1aa; }}
QFrame#cartaoOS[selecionado="true"] {{ border: 2px solid {PRIMARIA}; }}
QLabel#osNumero {{ color: {SUAVE}; font-size: 8.5pt; font-weight: 600; }}
QLabel#osCliente {{ font-weight: 700; }}
QLabel#osValor {{ font-weight: 700; color: {TEXTO}; }}

/* ---------- botões ---------- */
QPushButton {{
    background: white; border: 1px solid #d4d4d8; border-radius: 9px; padding: 8px 14px; font-weight: 600;
}}
QPushButton:hover {{ background: #fafafa; border-color: #a1a1aa; }}
QPushButton:pressed {{ background: #e4e4e7; }}
QPushButton:disabled {{ color: #a1a1aa; background: #f4f4f5; }}
QPushButton#primario {{ background: {PRIMARIA}; color: white; border: 1px solid {PRIMARIA}; }}
QPushButton#primario:hover {{ background: {PRIMARIA_ESCURA}; border-color: {PRIMARIA_ESCURA}; }}
QPushButton#sucesso {{ background: {ESCURO}; color: white; border: 1px solid {ESCURO}; }}
QPushButton#sucesso:hover {{ background: #3f3f46; border-color: #3f3f46; }}
QPushButton#perigo {{ background: white; color: {PERIGO}; border: 1px solid #f5c2c4; }}
QPushButton#perigo:hover {{ background: {PRIMARIA_CLARA}; }}

/* ---------- campos ---------- */
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit {{
    background: white; border: 1px solid #d4d4d8; border-radius: 8px; padding: 7px 8px;
    selection-background-color: {PRIMARIA}; selection-color: white;
}}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus,
QDoubleSpinBox:focus, QDateEdit:focus {{ border: 2px solid {PRIMARIA}; padding: 6px 7px; }}
QLineEdit#busca {{ padding: 9px 10px; border-radius: 10px; font-size: 10.5pt; }}
QComboBox::drop-down, QDateEdit::drop-down {{ border: none; width: 26px; subcontrol-position: center right; }}
QComboBox::down-arrow, QDateEdit::down-arrow {{ image: url("{SETA}"); width: 12px; height: 8px; }}
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button {{ width: 0px; border: none; }}
QAbstractSpinBox::up-arrow, QAbstractSpinBox::down-arrow {{ width: 0px; height: 0px; }}
QComboBox QAbstractItemView {{ background: white; border: 1px solid {BORDA}; selection-background-color: {PRIMARIA_CLARA};
    selection-color: {TEXTO}; }}
/* lista do select sempre abre logo abaixo do campo, com a mesma largura (como um select de página web) */
QComboBox {{ combobox-popup: 0; }}
QComboBox QAbstractItemView {{ outline: none; padding: 2px; }}
QComboBox QAbstractItemView::item {{ min-height: 26px; padding: 2px 6px; }}
QComboBox QAbstractItemView::item:selected, QComboBox QAbstractItemView::item:hover {{
    background: {PRIMARIA_CLARA}; color: {TEXTO}; }}
/* editores dentro das tabelas (duplo clique na célula) ficam compactos para caber na linha */
QTableView QLineEdit, QTableView QComboBox, QTableView QAbstractSpinBox {{ padding: 2px 6px; border-radius: 4px; }}
QTableView QLineEdit:focus, QTableView QComboBox:focus, QTableView QAbstractSpinBox:focus {{ padding: 1px 5px; }}
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border: 2px solid #a1a1aa; border-radius: 5px; background: white; }}
QCheckBox::indicator:checked {{ background: {PRIMARIA}; border-color: {PRIMARIA}; }}
QLabel#rotuloCampo {{ color: #3f3f46; font-weight: 600; }}

/* ---------- tabelas e listas ----------
   O fundo branco arredondado é pintado pela própria tabela; a área interna (viewport) e o
   cabeçalho ficam transparentes para não "vazar" quadrados pelos cantos arredondados. */
QTableWidget, QListWidget, QTreeWidget {{
    background: white; border: 1px solid {BORDA}; border-radius: 12px; gridline-color: transparent;
    alternate-background-color: #fafafa; selection-background-color: {PRIMARIA_CLARA}; selection-color: {TEXTO};
    padding: 2px;
}}
QAbstractScrollArea > QWidget#qt_scrollarea_viewport {{ background: transparent; }}
QTableWidget::item {{ padding: 6px; border-bottom: 1px solid #f4f4f5; }}
QHeaderView {{ background: transparent; border: none; }}
QHeaderView::section {{
    background: transparent; color: {SUAVE}; border: none; border-bottom: 1px solid {BORDA};
    padding: 8px 6px; font-weight: 600; font-size: 9pt;
}}
QTableCornerButton::section {{ background: transparent; border: none; }}
QListWidget::item {{ padding: 6px; border-radius: 8px; }}
QListWidget::item:selected {{ background: {PRIMARIA_CLARA}; color: {TEXTO}; }}

/* ---------- abas ---------- */
QTabWidget::pane {{ border: 1px solid {BORDA}; border-radius: 12px; background: white; top: -1px; }}
QTabWidget > QStackedWidget > QWidget {{ background: transparent; }}
QTabBar::tab {{
    background: transparent; padding: 9px 16px; margin-right: 4px; color: {SUAVE}; font-weight: 600;
    border: none; border-bottom: 3px solid transparent;
}}
QTabBar::tab:selected {{ color: {PRIMARIA}; border-bottom: 3px solid {PRIMARIA}; }}
QTabBar::tab:hover {{ color: {TEXTO}; }}

QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #d4d4d8; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #d4d4d8; border-radius: 4px; min-width: 30px; }}
QToolTip {{ background: {ESCURO}; color: white; border: none; padding: 6px; border-radius: 6px; }}
QMenu {{ background: white; border: 1px solid {BORDA}; padding: 6px; border-radius: 8px; }}
QMenu::item {{ padding: 7px 18px 7px 10px; border-radius: 6px; }}
QMenu::item:selected {{ background: {PRIMARIA_CLARA}; color: {TEXTO}; }}
QMessageBox QLabel {{ font-size: 10pt; }}
"""
