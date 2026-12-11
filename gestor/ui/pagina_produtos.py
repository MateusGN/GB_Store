"""Tela de produtos (estoque) com componentes, fotos e ficha explodida."""

from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QFileDialog,
    QGridLayout,
    QHeaderView,
    QInputDialog,
    QLineEdit,
    QListView,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QScrollArea,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .. import db
from . import theme
from .icones import icone
from .pagina_componentes import ComponenteDialog, SeletorComponente
from .widgets import (
    Cartao,
    ImagemLabel,
    Tabela,
    aviso,
    botao,
    cabecalho,
    campo_busca,
    campo_moeda,
    campo_qtd,
    combo_editavel,
    confirmar,
    eh_imagem,
    linha,
    miniatura,
    moeda,
    numero,
    rotulo,
    secao,
    ver_arquivo,
)

FILTRO_IMAGENS = "Imagens (*.png *.jpg *.jpeg *.bmp *.gif *.webp)"
FILTRO_FICHA = "Imagens ou PDF (*.png *.jpg *.jpeg *.bmp *.gif *.webp *.pdf);;PDF (*.pdf);;" + FILTRO_IMAGENS


def icone_pdf() -> QIcon:
    p = QPixmap(140, 140)
    p.fill(Qt.transparent)
    from PySide6.QtGui import QColor, QFont, QPainter

    pt = QPainter(p)
    pt.setRenderHint(QPainter.Antialiasing)
    pt.setBrush(QColor("#fee2e2"))
    pt.setPen(QColor("#fca5a5"))
    pt.drawRoundedRect(20, 8, 100, 124, 12, 12)
    pt.setPen(QColor("#dc2626"))
    f = QFont("Segoe UI", 22)
    f.setBold(True)
    pt.setFont(f)
    pt.drawText(p.rect(), Qt.AlignCenter, "PDF")
    pt.end()
    return QIcon(p)


class GaleriaArquivos(QWidget):
    """Lista de arquivos (fotos ou fichas) com miniaturas, legenda e ordem."""

    def __init__(self, banco: db.Banco, tipo: str, dica: str):
        super().__init__()
        self.banco, self.tipo = banco, tipo
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 14, 14, 14)
        d = rotulo(dica, "dica")
        d.setWordWrap(True)
        lay.addWidget(d)
        self.lista = QListWidget()
        self.lista.setViewMode(QListView.IconMode)
        self.lista.setIconSize(QSize(150, 150))
        self.lista.setGridSize(QSize(180, 200))
        self.lista.setResizeMode(QListView.Adjust)
        self.lista.setMovement(QListView.Snap)
        self.lista.setDragDropMode(QAbstractItemView.InternalMove)
        self.lista.setWordWrap(True)
        self.lista.itemDoubleClicked.connect(self._ver)
        lay.addWidget(self.lista, 1)
        lay.addLayout(
            linha(
                botao("Adicionar arquivos", "primario", ao_clicar=self._adicionar, icone="mais"),
                botao("Ver", ao_clicar=self._ver, icone="ver"),
                botao("Legenda", ao_clicar=self._legenda, icone="editar"),
                None,
                botao("Remover", "perigo", ao_clicar=self._remover, icone="lixeira"),
            )
        )

    def caminho(self, dado) -> Path:
        return Path(dado["origem"]) if dado.get("origem") else self.banco.caminho_arquivo(self.tipo, dado["arquivo"])

    def _item(self, dado):
        cam = self.caminho(dado)
        it = QListWidgetItem(dado.get("legenda") or cam.name)
        if eh_imagem(cam):
            pix = miniatura(cam, 150)
            it.setIcon(QIcon(pix) if not pix.isNull() else QIcon())
        else:
            it.setIcon(icone_pdf())
        it.setData(Qt.UserRole, dado)
        it.setToolTip("Dê dois cliques para abrir")
        self.lista.addItem(it)

    def carregar(self, registros):
        self.lista.clear()
        for r in registros:
            self._item({"arquivo": r["arquivo"], "legenda": r["legenda"] or ""})

    def itens(self):
        return [self.lista.item(i).data(Qt.UserRole) for i in range(self.lista.count())]

    def _adicionar(self):
        filtro = FILTRO_IMAGENS if self.tipo == "foto" else FILTRO_FICHA
        arquivos, _ = QFileDialog.getOpenFileNames(self, "Escolher arquivos", str(Path.home()), filtro)
        for a in arquivos:
            self._item({"origem": a, "legenda": Path(a).stem})

    def _atual(self):
        it = self.lista.currentItem()
        if not it:
            aviso(self, "Selecione", "Selecione um arquivo da lista.")
        return it

    def _ver(self, *_):
        it = self._atual()
        if it:
            ver_arquivo(self.caminho(it.data(Qt.UserRole)), it.text(), self)

    def _legenda(self):
        it = self._atual()
        if not it:
            return
        dado = dict(it.data(Qt.UserRole))
        txt, ok = QInputDialog.getText(self, "Legenda", "Legenda do arquivo:", text=dado.get("legenda", ""))
        if ok:
            dado["legenda"] = txt
            it.setData(Qt.UserRole, dado)
            it.setText(txt or self.caminho(dado).name)

    def _remover(self):
        it = self._atual()
        if it and confirmar(self, "Remover", f"Remover “{it.text()}” deste produto?"):
            self.lista.takeItem(self.lista.row(it))


class ProdutoDialog(QDialog):
    def __init__(self, banco: db.Banco, pid=None, parent=None, aba_inicial=0):
        super().__init__(parent)
        self.banco, self.pid = banco, pid
        self.setWindowTitle("Editar produto" if pid else "Novo produto")
        self.resize(940, 700)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.addWidget(rotulo("Editar produto" if pid else "Novo produto", "titulo"))
        self.abas = QTabWidget()
        lay.addWidget(self.abas, 1)

        # ------------------------------------------------------- aba dados
        dados = QWidget()
        g = QGridLayout(dados)
        g.setContentsMargins(18, 18, 18, 18)
        g.setHorizontalSpacing(16)
        g.setVerticalSpacing(6)
        self.nome = QLineEdit()
        self.nome.setPlaceholderText("Ex.: Bomba periférica 1/2 CV")
        self.codigo = QLineEdit()
        self.categoria = combo_editavel(banco.categorias_em_uso())
        self.marca = QLineEdit()
        self.modelo = QLineEdit()
        self.potencia = QLineEdit()
        self.potencia.setPlaceholderText("Ex.: 1/2 CV, 650 W")
        self.tensao = QComboBox()
        self.tensao.setEditable(True)
        self.tensao.addItems(["", "127 V", "220 V", "Bivolt", "380 V (trifásico)", "12 V", "Bateria"])
        self.custo = campo_moeda()
        self.custo.setToolTip("Quanto este produto custou para a loja (usado no cálculo do lucro nas estatísticas)")
        self.preco = campo_moeda()
        self.qtd = campo_qtd()
        self.minimo = campo_qtd()
        self.local = QLineEdit()
        self.descricao = QPlainTextEdit()
        self.descricao.setPlaceholderText("Observações gerais, características, aplicação...")
        campos = [
            ("Nome do produto *", self.nome, 0, 0, 2),
            ("Código", self.codigo, 0, 2, 1),
            ("Categoria", self.categoria, 1, 0, 1),
            ("Marca", self.marca, 1, 1, 1),
            ("Modelo", self.modelo, 1, 2, 1),
            ("Potência", self.potencia, 2, 0, 1),
            ("Tensão", self.tensao, 2, 1, 1),
            ("Localização no estoque", self.local, 2, 2, 1),
            ("Preço de custo", self.custo, 3, 0, 1),
            ("Preço de venda", self.preco, 3, 1, 1),
            ("Quantidade em estoque", self.qtd, 3, 2, 1),
            ("Estoque mínimo", self.minimo, 4, 0, 1),
        ]
        for texto, w, r, c, span in campos:
            g.addWidget(rotulo(texto, "rotuloCampo"), r * 2, c, 1, span)
            g.addWidget(w, r * 2 + 1, c, 1, span)
        g.addWidget(rotulo("Descrição", "rotuloCampo"), 10, 0, 1, 3)
        g.addWidget(self.descricao, 11, 0, 1, 3)
        g.setRowStretch(11, 1)
        self.abas.addTab(dados, icone("lista", theme.SUAVE, theme.PRIMARIA), "Dados")

        # ------------------------------------------------- aba componentes
        comp = QWidget()
        lc = QVBoxLayout(comp)
        lc.setContentsMargins(14, 14, 14, 14)
        dica = rotulo(
            "Liste aqui as peças que compõem este produto (induzido, rolamentos, selo, capacitor...). "
            "Um componente já cadastrado pode ser usado em vários produtos — por exemplo, o mesmo induzido "
            "em dois modelos de bomba. A coluna “Também em” mostra em quantos outros produtos ele aparece.",
            "dica",
        )
        dica.setWordWrap(True)
        lc.addWidget(dica)
        self.tab_comp = QTableWidget(0, 6)
        self.tab_comp.setHorizontalHeaderLabels(
            ["Componente", "Tipo", "Especificação", "Qtd", "Posição / obs.", "Também em"]
        )
        self.tab_comp.verticalHeader().setVisible(False)
        self.tab_comp.verticalHeader().setDefaultSectionSize(38)
        self.tab_comp.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tab_comp.setAlternatingRowColors(True)
        self.tab_comp.setShowGrid(False)
        h = self.tab_comp.horizontalHeader()
        h.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        for i in range(6):
            h.setSectionResizeMode(i, QHeaderView.ResizeToContents)
        h.setSectionResizeMode(2, QHeaderView.Stretch)
        lc.addWidget(self.tab_comp, 1)
        lc.addWidget(rotulo("Dica: dê dois cliques na quantidade ou na posição para editar.", "suave"))
        lc.addLayout(
            linha(
                botao("Adicionar componente existente", "primario", ao_clicar=self._add_existente, icone="busca"),
                botao("Cadastrar novo e adicionar", ao_clicar=self._add_novo, icone="mais"),
                botao("Editar componente", ao_clicar=self._editar_comp, icone="editar"),
                None,
                botao("Remover do produto", "perigo", ao_clicar=self._remover_comp, icone="lixeira"),
            )
        )
        self.abas.addTab(comp, icone("componente", theme.SUAVE, theme.PRIMARIA), "Componentes")

        # ---------------------------------------------- fotos e ficha
        self.fotos = GaleriaArquivos(
            banco, "foto", "Fotos do produto. A primeira foto aparece na lista do estoque. Arraste para mudar a ordem."
        )
        self.abas.addTab(self.fotos, icone("imagem", theme.SUAVE, theme.PRIMARIA), "Fotos")
        self.fichas = GaleriaArquivos(
            banco,
            "ficha",
            "Ficha explodida / manual de peças. Pode ser imagem ou PDF. Dê dois cliques para abrir em tamanho grande.",
        )
        self.abas.addTab(self.fichas, icone("ficha", theme.SUAVE, theme.PRIMARIA), "Ficha explodida")

        lay.addLayout(
            linha(
                None,
                botao("Cancelar", ao_clicar=self.reject),
                botao("Salvar produto", "primario", ao_clicar=self._salvar, icone="salvar"),
            )
        )

        if pid:
            self._carregar()
        self.abas.setCurrentIndex(aba_inicial)

    # ------------------------------------------------------------------
    def _carregar(self):
        p = self.banco.obter_produto(self.pid)
        self.nome.setText(p["nome"] or "")
        self.codigo.setText(p["codigo"] or "")
        self.categoria.setCurrentText(p["categoria"] or "")
        self.marca.setText(p["marca"] or "")
        self.modelo.setText(p["modelo"] or "")
        self.potencia.setText(p["potencia"] or "")
        self.tensao.setCurrentText(p["tensao"] or "")
        self.custo.setValue(p["preco_custo"] or 0)
        self.preco.setValue(p["preco_venda"] or 0)
        self.qtd.setValue(p["quantidade"] or 0)
        self.minimo.setValue(p["estoque_minimo"] or 0)
        self.local.setText(p["localizacao"] or "")
        self.descricao.setPlainText(p["descricao"] or "")
        for c in self.banco.componentes_do_produto(self.pid):
            self._linha_comp(c["id"], c["qtd_no_produto"], c["observacao"])
        self.fotos.carregar(self.banco.arquivos_do_produto(self.pid, "foto"))
        self.fichas.carregar(self.banco.arquivos_do_produto(self.pid, "ficha"))

    def _ids_comp(self):
        return [self.tab_comp.item(r, 0).data(Qt.UserRole) for r in range(self.tab_comp.rowCount())]

    def _linha_comp(self, cid, qtd=1, obs=""):
        if cid in self._ids_comp():
            aviso(self, "Já adicionado", "Esse componente já está na lista deste produto.")
            return
        c = self.banco.obter_componente(cid)
        outros = len([p for p in self.banco.produtos_do_componente(cid) if p["id"] != self.pid])
        r = self.tab_comp.rowCount()
        self.tab_comp.insertRow(r)
        valores = [
            c["nome"],
            c["tipo"] or "",
            (c["especificacao"] or "").replace("\n", " "),
            numero(qtd),
            obs or "",
            f"{outros} outro(s)" if outros else "—",
        ]
        for col, v in enumerate(valores):
            it = QTableWidgetItem(v)
            if col not in (3, 4):
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            if col == 0:
                it.setData(Qt.UserRole, cid)
            if col == 5 and outros:
                it.setForeground(Qt.darkBlue)
                it.setToolTip(
                    "Também usado em: "
                    + ", ".join(p["nome"] for p in self.banco.produtos_do_componente(cid) if p["id"] != self.pid)
                )
            self.tab_comp.setItem(r, col, it)

    def _add_existente(self):
        s = SeletorComponente(self.banco, "Adicionar componente ao produto", parent=self)
        if s.exec() and s.componente_id:
            self._linha_comp(s.componente_id, s.qtd.value(), s.obs.text())

    def _add_novo(self):
        d = ComponenteDialog(self.banco, parent=self)
        if d.exec():
            self._linha_comp(d.cid)

    def _editar_comp(self):
        r = self.tab_comp.currentRow()
        if r < 0:
            return
        cid = self.tab_comp.item(r, 0).data(Qt.UserRole)
        if ComponenteDialog(self.banco, cid, self).exec():
            c = self.banco.obter_componente(cid)
            self.tab_comp.item(r, 0).setText(c["nome"])
            self.tab_comp.item(r, 1).setText(c["tipo"] or "")
            self.tab_comp.item(r, 2).setText((c["especificacao"] or "").replace("\n", " "))

    def _remover_comp(self):
        r = self.tab_comp.currentRow()
        if r >= 0:
            self.tab_comp.removeRow(r)

    def _salvar(self):
        if not self.nome.text().strip():
            self.abas.setCurrentIndex(0)
            aviso(self, "Campo obrigatório", "Informe o nome do produto.")
            return
        from .widgets import para_float

        dados = dict(
            nome=self.nome.text().strip(),
            codigo=self.codigo.text().strip(),
            categoria=self.categoria.currentText().strip(),
            marca=self.marca.text().strip(),
            modelo=self.modelo.text().strip(),
            potencia=self.potencia.text().strip(),
            tensao=self.tensao.currentText().strip(),
            descricao=self.descricao.toPlainText().strip(),
            preco_custo=self.custo.value(),
            preco_venda=self.preco.value(),
            quantidade=self.qtd.value(),
            estoque_minimo=self.minimo.value(),
            localizacao=self.local.text().strip(),
        )
        self.pid = self.banco.salvar_produto(dados, self.pid)
        itens = []
        for r in range(self.tab_comp.rowCount()):
            q = para_float(self.tab_comp.item(r, 3).text()) or 1
            itens.append((self.tab_comp.item(r, 0).data(Qt.UserRole), q, self.tab_comp.item(r, 4).text().strip()))
        self.banco.definir_componentes_produto(self.pid, itens)
        self.banco.definir_arquivos_produto(self.pid, "foto", self.fotos.itens())
        self.banco.definir_arquivos_produto(self.pid, "ficha", self.fichas.itens())
        self.accept()


class PaginaProdutos(QWidget):
    def __init__(self, banco: db.Banco, janela):
        super().__init__()
        self.banco, self.janela = banco, janela
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(14)
        lay.addLayout(
            linha(
                cabecalho(
                    "Estoque de produtos", "Bombas, furadeiras, ventiladores, máquinas de lavar e outros equipamentos."
                ),
                None,
                botao("Novo produto", "primario", ao_clicar=self.novo, icone="mais"),
            )
        )
        self.busca = campo_busca("Buscar por nome, código, marca ou modelo...", self.atualizar)
        self.categoria = QComboBox()
        self.categoria.setMinimumWidth(200)
        self.categoria.currentIndexChanged.connect(self.atualizar)
        lay.addLayout(linha(self.busca, self.categoria))

        split = QSplitter(Qt.Horizontal)
        split.setHandleWidth(18)
        split.setChildrenCollapsible(False)
        esq = QWidget()
        le = QVBoxLayout(esq)
        le.setContentsMargins(0, 0, 0, 0)
        self.tabela = Tabela(
            ["Código", "Produto", "Categoria", "Marca / Modelo", "Estoque", "Preço", "Peças"], esticar=1
        )
        self.tabela.itemSelectionChanged.connect(self._detalhe)
        self.tabela.doubleClicked.connect(self.editar)
        le.addWidget(self.tabela)
        le.addLayout(
            linha(
                botao("Editar", ao_clicar=self.editar, icone="editar"),
                None,
                botao("Excluir", "perigo", ao_clicar=self.excluir, icone="lixeira"),
            )
        )
        split.addWidget(esq)

        # painel de detalhes
        self.painel = Cartao()
        self.painel.setMinimumWidth(340)
        self.foto = ImagemLabel(200)
        self.foto.clicado.connect(self._ver_foto)
        self.d_nome = rotulo("Selecione um produto", "secao")
        self.d_nome.setWordWrap(True)
        self.d_cat = rotulo("", "chip")
        self.d_info = rotulo("", "suave")
        self.d_info.setTextFormat(Qt.RichText)
        self.d_info.setWordWrap(True)
        self.lista_comp = QListWidget()
        self.lista_comp.setMinimumHeight(120)
        self.btn_ficha = botao("Abrir ficha explodida", "primario", ao_clicar=self._abrir_ficha, icone="ficha")
        self.btn_fotos = botao("Fotos", ao_clicar=lambda: self.editar(aba=2), icone="imagem")
        self.painel.lay.addWidget(self.foto)
        self.painel.lay.addWidget(self.d_nome)
        self.painel.lay.addLayout(linha(self.d_cat, esticar_fim=True))
        self.painel.lay.addWidget(self.d_info)
        self.painel.lay.addWidget(secao("Componentes", "componente"))
        self.painel.lay.addWidget(self.lista_comp, 1)
        self.painel.lay.addLayout(linha(self.btn_ficha, self.btn_fotos))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.painel)
        scroll.setMinimumWidth(360)
        split.addWidget(scroll)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 1)
        lay.addWidget(split, 1)

    def atualizar(self, *_):
        atual = self.categoria.currentData()
        self.categoria.blockSignals(True)
        self.categoria.clear()
        self.categoria.addItem("Todas as categorias", None)
        for c in self.banco.categorias_em_uso():
            self.categoria.addItem(c, c)
        i = self.categoria.findData(atual)
        self.categoria.setCurrentIndex(max(i, 0))
        self.categoria.blockSignals(False)

        sel = self.tabela.id_selecionado()
        dados = self.banco.listar_produtos(self.busca.text(), self.categoria.currentData())
        self.tabela.preencher(
            [
                [
                    p["codigo"],
                    p["nome"],
                    p["categoria"],
                    " ".join(x for x in (p["marca"], p["modelo"]) if x),
                    numero(p["quantidade"]),
                    moeda(p["preco_venda"]),
                    p["n_componentes"],
                ]
                for p in dados
            ],
            [p["id"] for p in dados],
            alinhar_direita=(4, 5, 6),
            cores={
                (r, 4): "#dc2626"
                for r, p in enumerate(dados)
                if (p["estoque_minimo"] or 0) > 0 and (p["quantidade"] or 0) <= p["estoque_minimo"]
            },
        )
        if sel:
            self.tabela.selecionar_id(sel)
        elif dados:
            self.tabela.selectRow(0)
        self._detalhe()

    def _detalhe(self):
        pid = self.tabela.id_selecionado()
        self.lista_comp.clear()
        self.btn_ficha.setEnabled(bool(pid))
        self.btn_fotos.setEnabled(bool(pid))
        if not pid:
            self.d_nome.setText("Selecione um produto")
            self.d_cat.hide()
            self.d_info.setText("")
            self.foto.definir(None)
            return
        p = self.banco.obter_produto(pid)
        fotos = self.banco.arquivos_do_produto(pid, "foto")
        self._foto_atual = self.banco.caminho_arquivo("foto", fotos[0]["arquivo"]) if fotos else None
        self.foto.definir(self._foto_atual)
        self.d_nome.setText(p["nome"])
        self.d_cat.setText(p["categoria"] or "Sem categoria")
        self.d_cat.show()
        fichas = self.banco.arquivos_do_produto(pid, "ficha")
        info = [
            f"<b>Marca / modelo:</b> {' '.join(x for x in (p['marca'], p['modelo']) if x) or '—'}",
            f"<b>Potência:</b> {p['potencia'] or '—'} &nbsp; <b>Tensão:</b> {p['tensao'] or '—'}",
            f"<b>Estoque:</b> {numero(p['quantidade'])} &nbsp; <b>Preço:</b> {moeda(p['preco_venda'])}",
            f"<b>Localização:</b> {p['localizacao'] or '—'}",
            f"<b>Fotos:</b> {len(fotos)} &nbsp; <b>Fichas explodidas:</b> {len(fichas)}",
        ]
        if p["descricao"]:
            info.append(p["descricao"].replace("\n", "<br>"))
        self.d_info.setText("<br>".join(info))
        self.btn_ficha.setEnabled(bool(fichas))
        comps = self.banco.componentes_do_produto(pid)
        for c in comps:
            txt = f"{c['nome']}  ×{numero(c['qtd_no_produto'])}"
            if c["outros_produtos"]:
                txt += f"   (também em +{c['outros_produtos']})"
            it = QListWidgetItem(txt)
            it.setToolTip(f"{c['tipo'] or ''}\n{c['especificacao'] or ''}\nEstoque: {numero(c['quantidade'])}")
            self.lista_comp.addItem(it)
        if not comps:
            self.lista_comp.addItem("Nenhum componente cadastrado.")

    def _ver_foto(self):
        if getattr(self, "_foto_atual", None):
            ver_arquivo(self._foto_atual, self.d_nome.text(), self)

    def _abrir_ficha(self):
        pid = self.tabela.id_selecionado()
        if not pid:
            return
        fichas = self.banco.arquivos_do_produto(pid, "ficha")
        if not fichas:
            return
        if len(fichas) == 1:
            f = fichas[0]
        else:
            nomes = [f["legenda"] or f["arquivo"] for f in fichas]
            esc, ok = QInputDialog.getItem(self, "Ficha explodida", "Qual arquivo abrir?", nomes, 0, False)
            if not ok:
                return
            f = fichas[nomes.index(esc)]
        ver_arquivo(self.banco.caminho_arquivo("ficha", f["arquivo"]), f["legenda"] or "Ficha explodida", self)

    def novo(self):
        d = ProdutoDialog(self.banco, parent=self)
        if d.exec():
            self.atualizar()
            self.tabela.selecionar_id(d.pid)

    def editar(self, *_, aba=0):
        pid = self.tabela.id_selecionado()
        if pid and ProdutoDialog(self.banco, pid, self, aba_inicial=aba).exec():
            self.atualizar()

    def excluir(self):
        pid = self.tabela.id_selecionado()
        if not pid:
            return
        p = self.banco.obter_produto(pid)
        if confirmar(
            self,
            "Excluir produto",
            f"Excluir o produto “{p['nome']}”?\n\n"
            "As fotos e fichas dele serão apagadas. "
            "Os componentes continuam cadastrados.",
        ):
            self.banco.excluir_produto(pid)
            self.atualizar()
