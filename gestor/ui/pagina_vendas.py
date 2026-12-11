"""Ordens de venda: venda de produtos (bombas, motores...) e peças do estoque, sem equipamento para consertar."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QMenu,
    QPlainTextEdit,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .. import db
from . import theme
from .icones import icone
from .pagina_clientes import ClienteDialog
from .pagina_componentes import SeletorComponente
from .pagina_os import icone_cor
from .widgets import (
    Cartao,
    StatusDelegate,
    Tabela,
    aviso,
    botao,
    cabecalho,
    campo_busca,
    campo_data,
    campo_moeda,
    campo_qtd,
    combo_editavel,
    confirmar,
    data_br,
    data_iso,
    definir_data,
    linha,
    moeda,
    numero,
    para_float,
    rotulo,
    secao,
)

TIPO_PRODUTO, TIPO_PECA, TIPO_AVULSO = "Produto", "Peça", "Avulso"


def tratar_estoque_venda(banco: db.Banco, vid, parent):
    """Depois de salvar/mudar status: baixa o estoque ao concluir ou devolve ao sair de 'Concluída'."""
    v = banco.obter_venda(vid)
    if not v:
        return
    if v["status"] == "Concluída" and not v["estoque_baixado"]:
        itens = [i for i in banco.itens_venda(vid) if i["produto_id"] or i["componente_id"]]
        if not itens:
            return
        lista = "\n".join(
            f"• {numero(i['quantidade'])} × {i['descricao']} (em estoque: {numero(i['em_estoque'])})" for i in itens
        )
        if confirmar(
            parent,
            "Baixa no estoque",
            f"Esta venda tem itens do estoque:\n\n{lista}\n\nDeseja dar baixa desses itens no estoque agora?",
        ):
            banco.baixar_estoque_venda(vid)
    elif v["status"] != "Concluída" and v["estoque_baixado"]:
        if confirmar(
            parent,
            "Devolver ao estoque",
            "Esta venda já tinha dado baixa no estoque.\nDeseja devolver os itens ao estoque?",
        ):
            banco.devolver_estoque_venda(vid)


# ====================================================== seletor de produto
class SeletorProduto(QDialog):
    """Escolhe um produto do catálogo (bomba, motor...) e a quantidade."""

    def __init__(self, banco: db.Banco, parent=None):
        super().__init__(parent)
        self.banco = banco
        self.setWindowTitle("Adicionar produto")
        self.resize(820, 560)
        lay = QVBoxLayout(self)
        lay.addWidget(rotulo("Adicionar produto", "titulo"))
        self.busca = campo_busca("Buscar por nome, código, marca ou modelo...", self._carregar)
        lay.addWidget(self.busca)
        self.tabela = Tabela(["Código", "Produto", "Categoria", "Marca / modelo", "Estoque", "Preço venda"], esticar=1)
        self.tabela.doubleClicked.connect(self._ok)
        lay.addWidget(self.tabela, 1)
        form = QFormLayout()
        self.qtd = campo_qtd(2)
        self.qtd.setMinimum(0.01)
        self.qtd.setValue(1)
        form.addRow("Quantidade", self.qtd)
        lay.addLayout(form)
        lay.addLayout(
            linha(None, botao("Cancelar", ao_clicar=self.reject), botao("Adicionar", "primario", ao_clicar=self._ok))
        )
        self.produto_id = None
        self._carregar()

    def _carregar(self, *_):
        dados = self.banco.listar_produtos(self.busca.text())
        self.tabela.preencher(
            [
                [
                    p["codigo"],
                    p["nome"],
                    p["categoria"],
                    " ".join(x for x in (p["marca"], p["modelo"]) if x),
                    numero(p["quantidade"]),
                    moeda(p["preco_venda"]),
                ]
                for p in dados
            ],
            [p["id"] for p in dados],
            alinhar_direita=(4, 5),
        )
        if dados:
            self.tabela.selectRow(0)

    def _ok(self, *_):
        pid = self.tabela.id_selecionado()
        if not pid:
            aviso(self, "Selecione", "Selecione um produto na lista.")
            return
        self.produto_id = pid
        self.accept()


# ======================================================= janela da venda
class VendaDialog(QDialog):
    COL_DESC, COL_TIPO, COL_QTD, COL_UN, COL_VALOR, COL_TOTAL = range(6)

    def __init__(self, banco: db.Banco, vid=None, parent=None, cliente_id=None):
        super().__init__(parent)
        self.banco, self.vid = banco, vid
        titulo = f"Ordem de venda Nº {db.numero_venda(vid)}" if vid else "Nova ordem de venda"
        self.setWindowTitle(titulo)
        self.resize(1020, 760)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        lay.setSpacing(10)
        topo = QHBoxLayout()
        topo.addWidget(rotulo(titulo, "titulo"))
        topo.addStretch()
        topo.addWidget(rotulo("Status:", "rotuloCampo"))
        self.status = QComboBox()
        for s, cor in db.STATUS_VENDA:
            self.status.addItem(icone_cor(cor), s)
        self.status.setMinimumWidth(200)
        topo.addWidget(self.status)
        lay.addLayout(topo)

        # ------------------------------------------------ cliente e dados
        dados = Cartao()
        dados.lay.addWidget(secao("Cliente e pagamento", "clientes"))
        self.cliente = QComboBox()
        self.cliente.setEditable(True)
        self.cliente.setInsertPolicy(QComboBox.NoInsert)
        self.cliente.completer().setFilterMode(Qt.MatchContains)
        self.cliente.completer().setCompletionMode(self.cliente.completer().CompletionMode.PopupCompletion)
        self.cliente.lineEdit().setPlaceholderText("Digite para buscar um cliente cadastrado...")
        self._carregar_clientes()
        self.data = campo_data()
        self.pagamento = combo_editavel(db.FORMAS_PAGAMENTO)
        self.pagamento.lineEdit().setPlaceholderText("Forma de pagamento")
        g = QHBoxLayout()
        g.setSpacing(12)
        col_cli = QVBoxLayout()
        col_cli.addWidget(rotulo("Cliente (opcional, deixe em branco para venda de balcão)", "rotuloCampo"))
        lin_cli = linha(self.cliente, botao("Novo cliente", icone="cliente_novo", ao_clicar=self._novo_cliente))
        lin_cli.setStretch(0, 1)
        col_cli.addLayout(lin_cli)
        g.addLayout(col_cli, 3)
        col_data = QVBoxLayout()
        col_data.addWidget(rotulo("Data da venda", "rotuloCampo"))
        col_data.addWidget(self.data)
        g.addLayout(col_data, 1)
        col_pg = QVBoxLayout()
        col_pg.addWidget(rotulo("Forma de pagamento", "rotuloCampo"))
        col_pg.addWidget(self.pagamento)
        g.addLayout(col_pg, 1)
        dados.lay.addLayout(g)
        lay.addWidget(dados)

        # ---------------------------------------------------------- itens
        itens = Cartao()
        itens.lay.addWidget(secao("Itens vendidos", "venda"))
        d = rotulo(
            "Adicione produtos do catálogo (bombas, motores...) ou peças do estoque; o preço de venda é puxado "
            "automaticamente. Dê dois cliques numa célula para alterar descrição, quantidade, unidade ou valor.",
            "dica",
        )
        d.setWordWrap(True)
        itens.lay.addWidget(d)
        self.itens = QTableWidget(0, 6)
        self.itens.setHorizontalHeaderLabels(["Descrição", "Tipo", "Qtd", "Un", "Valor unit.", "Total"])
        self.itens.verticalHeader().setVisible(False)
        self.itens.verticalHeader().setDefaultSectionSize(38)
        self.itens.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.itens.setAlternatingRowColors(True)
        self.itens.setShowGrid(False)
        h = self.itens.horizontalHeader()
        h.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        h.setSectionResizeMode(0, QHeaderView.Stretch)
        for c, w in ((1, 80), (2, 70), (3, 60), (4, 130), (5, 130)):
            h.setSectionResizeMode(c, QHeaderView.Fixed)
            self.itens.setColumnWidth(c, w)
        self.itens.itemChanged.connect(self._item_mudou)
        itens.lay.addWidget(self.itens, 1)
        itens.lay.addLayout(
            linha(
                botao("Adicionar produto", "primario", icone="produto", ao_clicar=self._add_produto),
                botao("Adicionar peça do estoque", icone="componente", ao_clicar=self._add_peca),
                botao("Item avulso", icone="mais", ao_clicar=self._add_avulso),
                None,
                botao("Remover item", "perigo", icone="lixeira", ao_clicar=self._remover_item),
            )
        )
        lay.addWidget(itens, 1)

        # ------------------------------------------------- totais / obs
        rod = Cartao()
        rh = QHBoxLayout()
        ft = QFormLayout()
        ft.setLabelAlignment(Qt.AlignRight)
        self.lbl_sub = rotulo("R$ 0,00")
        self.desconto = campo_moeda()
        self.desconto.valueChanged.connect(self._recalcular)
        ft.addRow("Subtotal dos itens:", self.lbl_sub)
        ft.addRow("Desconto:", self.desconto)
        rh.addLayout(ft, 1)
        col_obs = QVBoxLayout()
        col_obs.addWidget(rotulo("Observações", "rotuloCampo"))
        self.observacoes = QPlainTextEdit()
        self.observacoes.setPlaceholderText("Ex.: entrega combinada para sexta, garantia de 90 dias...")
        self.observacoes.setFixedHeight(70)
        col_obs.addWidget(self.observacoes)
        rh.addSpacing(12)
        rh.addLayout(col_obs, 2)
        rod.lay.addLayout(rh)
        lay.addWidget(rod)

        self.lbl_total = rotulo("Total: R$ 0,00", "total")
        lay.addLayout(
            linha(
                self.lbl_total,
                None,
                botao("Cancelar", ao_clicar=self.reject),
                botao("Salvar", "primario", icone="salvar", ao_clicar=self._salvar),
            )
        )

        if vid:
            self._carregar()
        else:
            self.cliente.setCurrentIndex(-1)
            self.cliente.setEditText("")
            if cliente_id:
                self._selecionar_cliente(cliente_id)
        self._recalcular()

    # ---------------------------------------------------------- clientes
    def _carregar_clientes(self):
        self.cliente.blockSignals(True)
        self.cliente.clear()
        for c in self.banco.listar_clientes():
            extra = f"  —  {c['telefone'] or c['whatsapp']}" if (c["telefone"] or c["whatsapp"]) else ""
            self.cliente.addItem(f"{c['nome']}{extra}", c["id"])
        self.cliente.blockSignals(False)

    def _selecionar_cliente(self, cid):
        i = self.cliente.findData(cid)
        if i >= 0:
            self.cliente.setCurrentIndex(i)

    def _cliente_id(self):
        texto = self.cliente.currentText().strip()
        i = self.cliente.findText(texto)
        return self.cliente.itemData(i) if i >= 0 else None

    def _novo_cliente(self):
        texto = self.cliente.currentText().strip() if not self._cliente_id() else ""
        d = ClienteDialog(self.banco, parent=self, nome_inicial=texto)
        if d.exec():
            self._carregar_clientes()
            self._selecionar_cliente(d.cid)

    # ------------------------------------------------------------- itens
    def _nova_linha(self, descricao, qtd, valor, tipo=TIPO_AVULSO, ref_id=None, unidade="un", custo=0.0):
        self.itens.blockSignals(True)
        r = self.itens.rowCount()
        self.itens.insertRow(r)
        d = QTableWidgetItem(descricao)
        d.setData(Qt.UserRole, (tipo, ref_id))
        d.setData(Qt.UserRole + 1, custo or 0.0)
        if tipo == TIPO_PRODUTO:
            d.setIcon(icone("produto", theme.SUAVE))
        elif tipo == TIPO_PECA:
            d.setIcon(icone("componente", theme.SUAVE))
        self.itens.setItem(r, self.COL_DESC, d)
        t = QTableWidgetItem(tipo)
        t.setFlags(t.flags() & ~Qt.ItemIsEditable)
        self.itens.setItem(r, self.COL_TIPO, t)
        q = QTableWidgetItem(numero(qtd))
        q.setTextAlignment(Qt.AlignCenter)
        self.itens.setItem(r, self.COL_QTD, q)
        u = QTableWidgetItem(unidade or "un")
        u.setTextAlignment(Qt.AlignCenter)
        self.itens.setItem(r, self.COL_UN, u)
        v = QTableWidgetItem(moeda(valor))
        v.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.itens.setItem(r, self.COL_VALOR, v)
        tot = QTableWidgetItem("")
        tot.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        tot.setFlags(tot.flags() & ~Qt.ItemIsEditable)
        self.itens.setItem(r, self.COL_TOTAL, tot)
        self.itens.blockSignals(False)
        self._recalcular()
        return r

    def _item_mudou(self, item):
        if item.column() in (self.COL_QTD, self.COL_VALOR):
            self.itens.blockSignals(True)
            v = para_float(item.text())
            item.setText(numero(v) if item.column() == self.COL_QTD else moeda(v))
            self.itens.blockSignals(False)
        self._recalcular()

    def _add_produto(self):
        s = SeletorProduto(self.banco, self)
        if s.exec() and s.produto_id:
            p = self.banco.obter_produto(s.produto_id)
            desc = " ".join(x for x in (p["nome"], p["marca"], p["modelo"]) if x)
            if p["codigo"]:
                desc += f" ({p['codigo']})"
            self._nova_linha(
                desc, s.qtd.value(), p["preco_venda"] or 0, TIPO_PRODUTO, p["id"], "un", p["preco_custo"] or 0
            )

    def _add_peca(self):
        s = SeletorComponente(self.banco, "Adicionar peça do estoque", com_obs=False, parent=self)
        if s.exec() and s.componente_id:
            c = self.banco.obter_componente(s.componente_id)
            desc = c["nome"] + (f" ({c['codigo']})" if c["codigo"] else "")
            self._nova_linha(
                desc,
                s.qtd.value(),
                c["preco_venda"] or 0,
                TIPO_PECA,
                c["id"],
                c["unidade"] or "un",
                c["preco_custo"] or 0,
            )

    def _add_avulso(self):
        r = self._nova_linha("Item", 1, 0)
        self.itens.setCurrentCell(r, self.COL_DESC)
        self.itens.editItem(self.itens.item(r, self.COL_DESC))

    def _remover_item(self):
        r = self.itens.currentRow()
        if r >= 0:
            self.itens.removeRow(r)
            self._recalcular()

    def _lista_itens(self):
        res = []
        for r in range(self.itens.rowCount()):
            d = self.itens.item(r, self.COL_DESC)
            desc = d.text().strip()
            if not desc:
                continue
            tipo, ref = d.data(Qt.UserRole) or (TIPO_AVULSO, None)
            res.append(
                dict(
                    produto_id=ref if tipo == TIPO_PRODUTO else None,
                    componente_id=ref if tipo == TIPO_PECA else None,
                    descricao=desc,
                    quantidade=para_float(self.itens.item(r, self.COL_QTD).text()),
                    unidade=self.itens.item(r, self.COL_UN).text().strip() or "un",
                    valor_unitario=para_float(self.itens.item(r, self.COL_VALOR).text()),
                    custo_unitario=d.data(Qt.UserRole + 1) or 0,
                )
            )
        return res

    def _recalcular(self, *_):
        sub = 0.0
        self.itens.blockSignals(True)
        for r in range(self.itens.rowCount()):
            q = para_float(self.itens.item(r, self.COL_QTD).text())
            v = para_float(self.itens.item(r, self.COL_VALOR).text())
            sub += q * v
            self.itens.item(r, self.COL_TOTAL).setText(moeda(q * v))
        self.itens.blockSignals(False)
        self.lbl_sub.setText(moeda(sub))
        self.lbl_total.setText(f"Total: {moeda(sub - self.desconto.value())}")

    # ---------------------------------------------------------- carregar
    def _carregar(self):
        v = self.banco.obter_venda(self.vid)
        self.status.setCurrentText(v["status"])
        if v["cliente_id"]:
            self._selecionar_cliente(v["cliente_id"])
        else:
            self.cliente.setCurrentIndex(-1)
            self.cliente.setEditText("")
        definir_data(self.data, v["data_venda"])
        self.pagamento.setCurrentText(v["forma_pagamento"] or "")
        self.desconto.setValue(v["desconto"] or 0)
        self.observacoes.setPlainText(v["observacoes"] or "")
        for it in self.banco.itens_venda(self.vid):
            if it["produto_id"]:
                tipo, ref = TIPO_PRODUTO, it["produto_id"]
            elif it["componente_id"]:
                tipo, ref = TIPO_PECA, it["componente_id"]
            else:
                tipo, ref = TIPO_AVULSO, None
            self._nova_linha(
                it["descricao"],
                it["quantidade"],
                it["valor_unitario"],
                tipo,
                ref,
                it["unidade"] or "un",
                it["custo_unitario"],
            )

    # ------------------------------------------------------------ salvar
    def _salvar(self) -> bool:
        cid = self._cliente_id()
        texto_cli = self.cliente.currentText().strip()
        if not cid and texto_cli:
            if confirmar(
                self, "Cliente não cadastrado", f"“{texto_cli}” não está cadastrado.\nDeseja cadastrar agora?"
            ):
                self._novo_cliente()
                cid = self._cliente_id()
            if not cid:
                aviso(self, "Cliente", "Selecione um cliente cadastrado ou deixe o campo em branco.")
                return False
        itens = self._lista_itens()
        if not itens:
            aviso(self, "Sem itens", "Adicione pelo menos um produto ou peça à venda.")
            return False
        dados = dict(
            cliente_id=cid,
            data_venda=data_iso(self.data),
            status=self.status.currentText(),
            forma_pagamento=self.pagamento.currentText().strip(),
            desconto=self.desconto.value(),
            observacoes=self.observacoes.toPlainText().strip(),
        )
        self.vid = self.banco.salvar_venda(dados, itens, self.vid)
        tratar_estoque_venda(self.banco, self.vid, self)
        self.accept()
        return True


# ================================================================= página
class PaginaVendas(QWidget):
    def __init__(self, banco: db.Banco, janela):
        super().__init__()
        self.banco, self.janela = banco, janela
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 20)
        lay.setSpacing(14)
        lay.addLayout(
            linha(
                cabecalho(
                    "Ordens de venda",
                    "Venda de produtos e peças do estoque, sem equipamento para consertar. Dois cliques abrem a venda.",
                ),
                None,
                botao("Nova ordem de venda", "primario", icone="mais", ao_clicar=self.nova),
            )
        )

        self.busca = campo_busca("Buscar por nº da venda, cliente, item ou forma de pagamento...", self.atualizar)
        self.filtro_status = QComboBox()
        self.filtro_status.addItem("Todos os status", None)
        for s, cor in db.STATUS_VENDA:
            self.filtro_status.addItem(icone_cor(cor), s, s)
        self.filtro_status.setMinimumWidth(180)
        self.filtro_status.currentIndexChanged.connect(self.atualizar)
        lay.addLayout(linha(self.busca, self.filtro_status))

        cartao = Cartao()
        self.tabela = Tabela(["Nº", "Data", "Cliente", "Itens", "Pagamento", "Status", "Total"], esticar=3)
        self.tabela.setItemDelegateForColumn(5, StatusDelegate(db.COR_STATUS_VENDA, self.tabela))
        self.tabela.doubleClicked.connect(lambda *_: self.editar())
        self.tabela.itemSelectionChanged.connect(self._atualizar_botoes)
        self.tabela.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tabela.customContextMenuRequested.connect(self._menu)
        cartao.lay.addWidget(self.tabela)
        lay.addWidget(cartao, 1)

        self.lbl_resumo = rotulo("", "suave")
        self.btn_abrir = botao("Abrir / editar", icone="editar", ao_clicar=lambda: self.editar())
        self.btn_excluir = botao("Excluir", "perigo", icone="lixeira", ao_clicar=lambda: self.excluir())
        lay.addLayout(linha(self.lbl_resumo, None, self.btn_abrir, self.btn_excluir))
        self._atualizar_botoes()

    def atualizar(self, *_):
        sel = self.tabela.id_selecionado()
        dados = self.banco.listar_vendas(self.busca.text(), self.filtro_status.currentData())
        self.tabela.preencher(
            [
                [
                    db.numero_venda(v["id"]),
                    data_br(v["data_venda"]),
                    v["cliente_nome"] or "Balcão",
                    v["resumo_itens"] or "",
                    v["forma_pagamento"] or "",
                    v["status"],
                    moeda(v["total"]),
                ]
                for v in dados
            ],
            [v["id"] for v in dados],
            alinhar_direita=(6,),
        )
        if sel:
            self.tabela.selecionar_id(sel)
        concl = [v for v in dados if v["status"] == "Concluída"]
        self.lbl_resumo.setText(
            f"{len(dados)} venda(s) na lista  ·  {len(concl)} concluída(s) somando "
            f"{moeda(sum(v['total'] or 0 for v in concl))}"
        )
        self._atualizar_botoes()

    def _atualizar_botoes(self):
        tem = self.tabela.id_selecionado() is not None
        self.btn_abrir.setEnabled(tem)
        self.btn_excluir.setEnabled(tem)

    def _menu(self, pos):
        vid = self.tabela.id_selecionado()
        if not vid:
            return
        menu = QMenu(self)
        menu.addAction(icone("editar"), "Abrir / editar", lambda: self.editar(vid))
        sub = menu.addMenu(icone("status"), "Mudar status")
        atual = self.banco.obter_venda(vid)["status"]
        for s, cor in db.STATUS_VENDA:
            a = sub.addAction(icone_cor(cor), s)
            a.setEnabled(s != atual)
            a.triggered.connect(lambda _=False, st=s: self.mudar_status(vid, st))
        menu.addSeparator()
        menu.addAction(icone("lixeira", theme.PERIGO), "Excluir", lambda: self.excluir(vid))
        menu.exec(self.tabela.viewport().mapToGlobal(pos))

    def mudar_status(self, vid, status):
        self.banco.alterar_status_venda(vid, status)
        tratar_estoque_venda(self.banco, vid, self)
        self.atualizar()

    def nova(self, cliente_id=None):
        d = VendaDialog(self.banco, parent=self, cliente_id=cliente_id)
        if d.exec():
            self.atualizar()
            self.tabela.selecionar_id(d.vid)
            return d.vid

    def editar(self, vid=None):
        vid = vid or self.tabela.id_selecionado()
        if vid and VendaDialog(self.banco, vid, self).exec():
            self.atualizar()

    def excluir(self, vid=None):
        vid = vid or self.tabela.id_selecionado()
        if not vid:
            return
        v = self.banco.obter_venda(vid)
        if not confirmar(
            self,
            "Excluir venda",
            f"Excluir a ordem de venda Nº {db.numero_venda(vid)}?\nEssa ação não pode ser desfeita.",
        ):
            return
        if v["estoque_baixado"] and confirmar(
            self,
            "Devolver ao estoque",
            "Esta venda já deu baixa no estoque.\nDeseja devolver os itens ao estoque antes de excluir?",
        ):
            self.banco.devolver_estoque_venda(vid)
        self.banco.excluir_venda(vid)
        self.atualizar()
