"""Tela de ordens de serviço (quadro kanban) e janela de edição da OS / orçamento."""

from datetime import date

from PySide6.QtCore import QMimeData, Qt
from PySide6.QtGui import QAction, QColor, QDrag, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QScrollArea,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .. import db, nfse, paths
from . import theme
from .envio_orcamento import enviar_por_email, enviar_por_whatsapp, gerar_pdf
from .icones import icone
from .nfse_ui import abrir_nfse_da_os
from .pagina_clientes import ClienteDialog
from .pagina_componentes import SeletorComponente
from .widgets import (
    Cartao,
    abrir_arquivo,
    aviso,
    botao,
    cabecalho,
    campo_busca,
    campo_data,
    campo_moeda,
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
    ver_arquivo,
)

MIME_OS = "application/x-gestor-os"


def icone_cor(cor) -> QIcon:
    p = QPixmap(28, 28)
    p.fill(Qt.transparent)
    pt = QPainter(p)
    pt.setRenderHint(QPainter.Antialiasing)
    pt.setPen(Qt.NoPen)
    pt.setBrush(QColor(cor))
    pt.drawEllipse(6, 6, 16, 16)
    pt.end()
    p.setDevicePixelRatio(2)
    return QIcon(p)


def talvez_baixar_estoque(banco: db.Banco, oid, parent):
    os_ = banco.obter_os(oid)
    if os_["status"] not in ("Concluída", "Entregue"):
        return
    pecas = banco.pecas_para_baixa(oid)
    if not pecas:
        return
    lista = "\n".join(
        f"• {numero(p['quantidade'])} × {p['comp_nome']} (em estoque: {numero(p['em_estoque'])})" for p in pecas
    )
    if confirmar(
        parent,
        "Baixa no estoque",
        f"Esta OS usou peças do estoque:\n\n{lista}\n\nDeseja dar baixa dessas peças no estoque agora?",
    ):
        banco.baixar_estoque_os(oid)


def gerar_e_mostrar_pdf(banco: db.Banco, oid, parent):
    caminho = gerar_pdf(banco, oid, parent)
    if not caminho:
        return
    caixa = QMessageBox(parent)
    caixa.setIcon(QMessageBox.Information)
    caixa.setWindowTitle("PDF gerado")
    caixa.setText(f"Orçamento salvo em:\n{caminho}")
    abrir = caixa.addButton("Abrir PDF", QMessageBox.AcceptRole)
    pasta = caixa.addButton("Abrir pasta", QMessageBox.ActionRole)
    email = caixa.addButton("Enviar por e-mail", QMessageBox.ActionRole)
    email.setIcon(icone("email"))
    whats = caixa.addButton("WhatsApp", QMessageBox.ActionRole)
    whats.setIcon(icone("whatsapp"))
    caixa.addButton("Fechar", QMessageBox.RejectRole)
    caixa.exec()
    if caixa.clickedButton() is abrir:
        abrir_arquivo(caminho)
    elif caixa.clickedButton() is pasta:
        abrir_arquivo(caminho.parent)
    elif caixa.clickedButton() is email:
        enviar_por_email(banco, oid, parent)
    elif caixa.clickedButton() is whats:
        enviar_por_whatsapp(banco, oid, parent)


# ============================================================ janela da OS
class OSDialog(QDialog):
    COL_DESC, COL_QTD, COL_UN, COL_VALOR, COL_TOTAL = range(5)

    def __init__(self, banco: db.Banco, oid=None, parent=None, cliente_id=None):
        super().__init__(parent)
        self.banco, self.oid = banco, oid
        self.setWindowTitle(f"Ordem de serviço Nº {db.numero_os(oid)}" if oid else "Nova ordem de serviço")
        self.resize(1020, 780)
        cfg = banco.config()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 18, 20, 18)
        topo = QHBoxLayout()
        topo.addWidget(rotulo(f"Ordem de serviço Nº {db.numero_os(oid)}" if oid else "Nova ordem de serviço", "titulo"))
        topo.addStretch()
        topo.addWidget(rotulo("Status:", "rotuloCampo"))
        self.status = QComboBox()
        for s, cor in db.STATUS_OS:
            self.status.addItem(icone_cor(cor), s)
        self.status.setMinimumWidth(220)
        topo.addWidget(self.status)
        lay.addLayout(topo)

        self.abas = QTabWidget()
        lay.addWidget(self.abas, 1)

        # ======================================================= aba dados
        pag = QWidget()
        pag.setObjectName("transparente")
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(pag)
        lp = QVBoxLayout(pag)
        lp.setContentsMargins(16, 12, 16, 12)
        lp.setSpacing(6)

        lp.addWidget(secao("Cliente", "clientes"))
        self.cliente = QComboBox()
        self.cliente.setEditable(True)
        self.cliente.setInsertPolicy(QComboBox.NoInsert)
        self.cliente.completer().setFilterMode(Qt.MatchContains)
        self.cliente.completer().setCompletionMode(self.cliente.completer().CompletionMode.PopupCompletion)
        self.cliente.lineEdit().setPlaceholderText("Digite para buscar um cliente cadastrado...")
        self.cliente.currentIndexChanged.connect(self._info_cliente)
        self._carregar_clientes()
        lp.addLayout(linha(self.cliente, botao("Novo cliente", icone="cliente_novo", ao_clicar=self._novo_cliente)))
        self.info_cliente = rotulo("", "suave")
        lp.addWidget(self.info_cliente)

        lp.addSpacing(6)
        lp.addWidget(secao("Equipamento", "ferramenta"))
        g = QGridLayout()
        g.setHorizontalSpacing(12)
        g.setVerticalSpacing(4)
        self.produto = QComboBox()
        self.produto.addItem("— Não vincular a um produto do catálogo —", None)
        for p in banco.listar_produtos():
            self.produto.addItem(" ".join(x for x in (p["nome"], p["marca"], p["modelo"]) if x), p["id"])
        self.produto.currentIndexChanged.connect(self._produto_escolhido)
        self.btn_ficha = botao("Ver ficha explodida", icone="ficha", ao_clicar=self._ver_ficha)
        self.btn_ficha.setEnabled(False)
        self.equipamento = QLineEdit()
        self.equipamento.setPlaceholderText("Ex.: Bomba d'água periférica")
        self.marca = QLineEdit()
        self.modelo = QLineEdit()
        self.serie = QLineEdit()
        self.acessorios = QLineEdit()
        self.acessorios.setPlaceholderText("Ex.: com cabo, sem caixa")
        self.entrada = campo_data()
        self.previsao = campo_data(opcional=True)
        g.addWidget(rotulo("Produto do catálogo (opcional)", "rotuloCampo"), 0, 0, 1, 3)
        g.addWidget(self.produto, 1, 0, 1, 2)
        g.addWidget(self.btn_ficha, 1, 2)
        itens = [
            ("Equipamento *", self.equipamento, 2, 0),
            ("Marca", self.marca, 2, 1),
            ("Modelo", self.modelo, 2, 2),
            ("Nº de série", self.serie, 4, 0),
            ("Acessórios deixados", self.acessorios, 4, 1),
            ("Data de entrada", self.entrada, 6, 0),
            ("Previsão de entrega", self.previsao, 6, 1),
        ]
        for t, w, r, c in itens:
            g.addWidget(rotulo(t, "rotuloCampo"), r, c)
            g.addWidget(w, r + 1, c)
        lp.addLayout(g)

        lp.addSpacing(6)
        lp.addWidget(secao("Problema e serviço", "editar"))
        self.defeito = QPlainTextEdit()
        self.defeito.setPlaceholderText("O que o cliente relatou? Ex.: motor não liga, faz barulho, vazando água...")
        self.defeito.setFixedHeight(70)
        self.diagnostico = QPlainTextEdit()
        self.diagnostico.setPlaceholderText(
            "Serviço a executar (sai no PDF como “Serviço”). Ex.: rebobinamento do "
            "motor, troca de rolamentos e selo mecânico."
        )
        self.diagnostico.setFixedHeight(80)
        self.observacoes = QPlainTextEdit()
        self.observacoes.setPlaceholderText("Observações que vão no orçamento (opcional)")
        self.observacoes.setFixedHeight(55)
        lp.addWidget(rotulo("Defeito relatado", "rotuloCampo"))
        lp.addWidget(self.defeito)
        lp.addWidget(rotulo("Diagnóstico / serviço a executar", "rotuloCampo"))
        lp.addWidget(self.diagnostico)
        lp.addWidget(rotulo("Observações", "rotuloCampo"))
        lp.addWidget(self.observacoes)
        lp.addStretch()
        self.abas.addTab(scroll, icone("lista", theme.SUAVE, theme.PRIMARIA), "Dados da OS")

        # ================================================ aba peças/valores
        val = QWidget()
        lv = QVBoxLayout(val)
        lv.setContentsMargins(14, 14, 14, 14)
        d = rotulo(
            "Adicione peças do estoque (o preço de venda é puxado automaticamente) ou serviços avulsos. "
            "Dê dois cliques numa célula para alterar descrição, quantidade, unidade ou valor.",
            "dica",
        )
        d.setWordWrap(True)
        lv.addWidget(d)
        self.itens = QTableWidget(0, 5)
        self.itens.setHorizontalHeaderLabels(["Descrição", "Qtd", "Un", "Valor unit.", "Total"])
        self.itens.verticalHeader().setVisible(False)
        self.itens.verticalHeader().setDefaultSectionSize(38)
        self.itens.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.itens.setAlternatingRowColors(True)
        self.itens.setShowGrid(False)
        h = self.itens.horizontalHeader()
        h.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        h.setSectionResizeMode(0, QHeaderView.Stretch)
        for c, w in ((1, 70), (2, 60), (3, 130), (4, 130)):
            h.setSectionResizeMode(c, QHeaderView.Fixed)
            self.itens.setColumnWidth(c, w)
        self.itens.itemChanged.connect(self._item_mudou)
        lv.addWidget(self.itens, 1)
        lv.addLayout(
            linha(
                botao("Adicionar peça do estoque", "primario", icone="produto", ao_clicar=self._add_peca),
                botao("Adicionar serviço / item avulso", icone="mais", ao_clicar=self._add_avulso),
                None,
                botao("Remover item", "perigo", icone="lixeira", ao_clicar=self._remover_item),
            )
        )
        tot = Cartao()
        tot_h = QHBoxLayout()
        ft = QFormLayout()
        ft.setLabelAlignment(Qt.AlignRight)
        self.lbl_sub = rotulo("R$ 0,00")
        self.mao = campo_moeda()
        self.mao.valueChanged.connect(self._recalcular)
        self.desconto = campo_moeda()
        self.desconto.valueChanged.connect(self._recalcular)
        self.validade = QSpinBox()
        self.validade.setRange(0, 365)
        self.validade.setSuffix(" dias")
        self.garantia = QSpinBox()
        self.garantia.setRange(0, 3650)
        self.garantia.setSuffix(" dias")
        ft.addRow("Peças e serviços:", self.lbl_sub)
        ft.addRow("Mão de obra:", self.mao)
        ft.addRow("Desconto:", self.desconto)
        ft.addRow("Validade do orçamento:", self.validade)
        ft.addRow("Garantia do serviço:", self.garantia)
        tot_h.addLayout(ft, 1)
        cond = QVBoxLayout()
        cond.addWidget(rotulo("Condições comerciais (uma por linha)", "rotuloCampo"))
        self.condicoes = QPlainTextEdit()
        self.condicoes.setPlaceholderText("Ex.: Pagamento à vista ou PIX\nPrazo de execução: 5 dias úteis")
        cond.addWidget(self.condicoes)
        tot_h.addSpacing(12)
        tot_h.addLayout(cond, 1)
        tot.lay.addLayout(tot_h)
        lv.addWidget(tot)
        self.abas.addTab(val, icone("dinheiro", theme.SUAVE, theme.PRIMARIA), "Peças, valores e condições")

        # ====================================================== histórico
        self.historico = QListWidget()
        self.abas.addTab(self.historico, icone("historico", theme.SUAVE, theme.PRIMARIA), "Histórico")

        # ========================================================= rodapé
        self.lbl_total = rotulo("Total: R$ 0,00", "total")
        lay.addLayout(
            linha(
                self.lbl_total,
                None,
                botao("Salvar e gerar PDF", "sucesso", icone="pdf", ao_clicar=self._salvar_pdf),
                botao("Cancelar", ao_clicar=self.reject),
                botao("Salvar", "primario", icone="salvar", ao_clicar=self._salvar),
            )
        )

        # ===================================================== carregar
        self.validade.setValue(int(cfg.get("validade_padrao") or 15))
        self.garantia.setValue(int(cfg.get("garantia_padrao") or 90))
        if oid:
            self._carregar()
        else:
            self.condicoes.setPlainText(cfg.get("condicoes_padrao", ""))
            self.cliente.setCurrentIndex(-1)
            self.cliente.setEditText("")
            if cliente_id:
                self._selecionar_cliente(cliente_id)
        self._info_cliente()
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

    def _info_cliente(self, *_):
        cid = self._cliente_id()
        if not cid:
            self.info_cliente.setText("Nenhum cliente selecionado.")
            return
        c = self.banco.obter_cliente(cid)
        partes = [x for x in (c["telefone"], c["whatsapp"], c["email"], c["cidade"]) if x]
        self.info_cliente.setText("  ·  ".join(partes) or "Sem contato cadastrado")

    def _novo_cliente(self):
        texto = self.cliente.currentText().strip() if not self._cliente_id() else ""
        d = ClienteDialog(self.banco, parent=self, nome_inicial=texto)
        if d.exec():
            self._carregar_clientes()
            self._selecionar_cliente(d.cid)
            self._info_cliente()

    # ----------------------------------------------------------- produto
    def _produto_escolhido(self):
        pid = self.produto.currentData()
        self.btn_ficha.setEnabled(bool(pid and self.banco.arquivos_do_produto(pid, "ficha")))
        if not pid:
            return
        p = self.banco.obter_produto(pid)
        if not self.equipamento.text().strip():
            self.equipamento.setText(p["categoria"] or p["nome"])
        if not self.marca.text().strip():
            self.marca.setText(p["marca"] or "")
        if not self.modelo.text().strip():
            self.modelo.setText(p["modelo"] or p["nome"])

    def _ver_ficha(self):
        pid = self.produto.currentData()
        if not pid:
            return
        fichas = self.banco.arquivos_do_produto(pid, "ficha")
        if fichas:
            f = fichas[0]
            ver_arquivo(self.banco.caminho_arquivo("ficha", f["arquivo"]), f["legenda"] or "Ficha explodida", self)

    # ------------------------------------------------------------- itens
    def _nova_linha(self, descricao, qtd, valor, componente_id=None, unidade="un", custo=None):
        self.itens.blockSignals(True)
        r = self.itens.rowCount()
        self.itens.insertRow(r)
        d = QTableWidgetItem(descricao)
        d.setData(Qt.UserRole, componente_id)
        d.setData(Qt.UserRole + 1, custo)  # preço de custo na data (usado nas estatísticas)
        if componente_id:
            d.setIcon(icone("produto", theme.SUAVE))
            d.setToolTip("Peça do estoque")
        self.itens.setItem(r, self.COL_DESC, d)
        q = QTableWidgetItem(numero(qtd))
        q.setTextAlignment(Qt.AlignCenter)
        self.itens.setItem(r, self.COL_QTD, q)
        u = QTableWidgetItem(unidade or "un")
        u.setTextAlignment(Qt.AlignCenter)
        self.itens.setItem(r, self.COL_UN, u)
        v = QTableWidgetItem(moeda(valor))
        v.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.itens.setItem(r, self.COL_VALOR, v)
        t = QTableWidgetItem("")
        t.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
        t.setFlags(t.flags() & ~Qt.ItemIsEditable)
        self.itens.setItem(r, self.COL_TOTAL, t)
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

    def _add_peca(self):
        s = SeletorComponente(self.banco, "Adicionar peça do estoque", com_obs=False, parent=self)
        if s.exec() and s.componente_id:
            c = self.banco.obter_componente(s.componente_id)
            desc = c["nome"] + (f" ({c['codigo']})" if c["codigo"] else "")
            self._nova_linha(
                desc, s.qtd.value(), c["preco_venda"] or 0, c["id"], c["unidade"] or "un", c["preco_custo"] or 0
            )

    def _add_avulso(self):
        r = self._nova_linha("Serviço", 1, 0, unidade="sv")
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
            res.append(
                dict(
                    componente_id=d.data(Qt.UserRole),
                    descricao=desc,
                    custo_unitario=d.data(Qt.UserRole + 1),
                    quantidade=para_float(self.itens.item(r, self.COL_QTD).text()),
                    unidade=self.itens.item(r, self.COL_UN).text().strip() or "un",
                    valor_unitario=para_float(self.itens.item(r, self.COL_VALOR).text()),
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
        self.lbl_total.setText(f"Total: {moeda(sub + self.mao.value() - self.desconto.value())}")

    # ---------------------------------------------------------- carregar
    def _carregar(self):
        o = self.banco.obter_os(self.oid)
        self.status.setCurrentText(o["status"])
        if o["cliente_id"]:
            self._selecionar_cliente(o["cliente_id"])
        if o["produto_id"]:
            i = self.produto.findData(o["produto_id"])
            if i >= 0:
                self.produto.blockSignals(True)
                self.produto.setCurrentIndex(i)
                self.produto.blockSignals(False)
                self.btn_ficha.setEnabled(bool(self.banco.arquivos_do_produto(o["produto_id"], "ficha")))
        self.equipamento.setText(o["equipamento"] or "")
        self.marca.setText(o["marca"] or "")
        self.modelo.setText(o["modelo"] or "")
        self.serie.setText(o["numero_serie"] or "")
        self.acessorios.setText(o["acessorios"] or "")
        definir_data(self.entrada, o["data_entrada"])
        definir_data(self.previsao, o["data_previsao"])
        self.defeito.setPlainText(o["defeito"] or "")
        self.diagnostico.setPlainText(o["diagnostico"] or "")
        self.observacoes.setPlainText(o["observacoes"] or "")
        self.mao.setValue(o["mao_de_obra"] or 0)
        self.desconto.setValue(o["desconto"] or 0)
        self.validade.setValue(o["validade_dias"] or 0)
        self.garantia.setValue(o["garantia_dias"] or 0)
        self.condicoes.setPlainText(o["condicoes"] or "")
        self._data_saida = o["data_saida"]
        for it in self.banco.itens_os(self.oid):
            self._nova_linha(
                it["descricao"],
                it["quantidade"],
                it["valor_unitario"],
                it["componente_id"],
                it["unidade"] or "un",
                it["custo_unitario"],
            )
        for h in self.banco.historico_os(self.oid):
            data = data_br(h["data"]) + " " + (h["data"] or "")[11:16]
            self.historico.addItem(f"{data}   •   {h['status']}   —   {h['observacao'] or ''}")

    # ------------------------------------------------------------ salvar
    def _salvar(self) -> bool:
        cid = self._cliente_id()
        if not cid:
            self.abas.setCurrentIndex(0)
            if self.cliente.currentText().strip() and confirmar(
                self,
                "Cliente não cadastrado",
                f"“{self.cliente.currentText().strip()}” não está cadastrado.\nDeseja cadastrar agora?",
            ):
                self._novo_cliente()
                cid = self._cliente_id()
            if not cid:
                aviso(self, "Cliente", "Selecione ou cadastre o cliente desta ordem de serviço.")
                return False
        if not self.equipamento.text().strip():
            self.abas.setCurrentIndex(0)
            aviso(self, "Campo obrigatório", "Informe o equipamento.")
            return False
        status = self.status.currentText()
        saida = getattr(self, "_data_saida", None)
        if status == "Entregue" and not saida:
            saida = db.hoje()
        dados = dict(
            cliente_id=cid,
            produto_id=self.produto.currentData(),
            equipamento=self.equipamento.text().strip(),
            marca=self.marca.text().strip(),
            modelo=self.modelo.text().strip(),
            numero_serie=self.serie.text().strip(),
            acessorios=self.acessorios.text().strip(),
            defeito=self.defeito.toPlainText().strip(),
            diagnostico=self.diagnostico.toPlainText().strip(),
            observacoes=self.observacoes.toPlainText().strip(),
            status=status,
            data_entrada=data_iso(self.entrada),
            data_previsao=data_iso(self.previsao),
            data_saida=saida,
            mao_de_obra=self.mao.value(),
            desconto=self.desconto.value(),
            validade_dias=self.validade.value(),
            garantia_dias=self.garantia.value(),
            condicoes=self.condicoes.toPlainText().strip(),
        )
        self.oid = self.banco.salvar_os(dados, self._lista_itens(), self.oid)
        talvez_baixar_estoque(self.banco, self.oid, self)
        self.accept()
        return True

    def _salvar_pdf(self):
        if self._salvar():
            gerar_e_mostrar_pdf(self.banco, self.oid, self.parent())


# ========================================================== quadro kanban
class CartaoOS(QFrame):
    """Cartão de uma OS no quadro. Pode ser arrastado para outra coluna."""

    def __init__(self, os_row, pagina):
        super().__init__()
        self.oid = os_row["id"]
        self.pagina = pagina
        self._inicio_arrasto = None
        self.setObjectName("cartaoOS")
        self.setCursor(Qt.OpenHandCursor)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(3)
        topo = QHBoxLayout()
        topo.addWidget(rotulo(f"OS {db.numero_os(os_row['id'])}", "osNumero"))
        topo.addStretch()
        topo.addWidget(rotulo(moeda(os_row["total"]), "osValor"))
        lay.addLayout(topo)
        cli = rotulo(os_row["cliente_nome"] or "Sem cliente", "osCliente")
        cli.setWordWrap(True)
        lay.addWidget(cli)
        equip = " ".join(x for x in (os_row["equipamento"], os_row["marca"], os_row["modelo"]) if x)
        eq = rotulo(equip or "—", "suave")
        eq.setWordWrap(True)
        lay.addWidget(eq)
        datas = f"Entrada {data_br(os_row['data_entrada'])}"
        atrasada = False
        if os_row["data_previsao"]:
            datas += f"  ·  Previsão {data_br(os_row['data_previsao'])}"
            atrasada = (
                os_row["status"] in db.STATUS_EM_ANDAMENTO and os_row["data_previsao"][:10] < date.today().isoformat()
            )
        dl = rotulo(datas, "osNumero")
        if atrasada:
            dl.setStyleSheet(f"color: {theme.PERIGO};")
            dl.setToolTip("Previsão de entrega vencida")
        lay.addWidget(dl)
        if self.oid in getattr(pagina, "com_nota", ()):
            nf = rotulo("✔ NFS-e emitida", "osNumero")
            nf.setStyleSheet(f"color: {theme.SUCESSO};")
            lay.addWidget(nf)
        for w in self.findChildren(QLabel):
            w.setAttribute(Qt.WA_TransparentForMouseEvents)

    def definir_selecionado(self, sel: bool):
        self.setProperty("selecionado", "true" if sel else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._inicio_arrasto = e.position().toPoint()
            self.pagina.selecionar(self.oid)
        super().mousePressEvent(e)

    def mouseMoveEvent(self, e):
        if not (e.buttons() & Qt.LeftButton) or self._inicio_arrasto is None:
            return
        if (e.position().toPoint() - self._inicio_arrasto).manhattanLength() < QApplication.startDragDistance():
            return
        drag = QDrag(self)
        mime = QMimeData()
        mime.setData(MIME_OS, str(self.oid).encode())
        drag.setMimeData(mime)
        img = self.grab()
        drag.setPixmap(img)
        drag.setHotSpot(self._inicio_arrasto)
        self.setCursor(Qt.ClosedHandCursor)
        drag.exec(Qt.MoveAction)
        self._inicio_arrasto = None
        self.setCursor(Qt.OpenHandCursor)

    def mouseDoubleClickEvent(self, e):
        self.pagina.editar(oid=self.oid)

    def contextMenuEvent(self, e):
        self.pagina.selecionar(self.oid)
        self.pagina.menu_os(self.oid, e.globalPos())


class ColunaOS(QFrame):
    def __init__(self, status, cor, pagina):
        super().__init__()
        self.status, self.pagina = status, pagina
        self.setObjectName("coluna")
        self.setAcceptDrops(True)
        self.setFixedWidth(262)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 12, 10, 10)
        lay.setSpacing(8)
        topo = QHBoxLayout()
        bolinha = QLabel()
        bolinha.setFixedSize(10, 10)
        bolinha.setStyleSheet(f"background:{cor}; border-radius:5px;")
        topo.addWidget(bolinha)
        topo.addWidget(rotulo(status, "colunaTitulo"))
        topo.addStretch()
        self.contagem = rotulo("0", "colunaContagem")
        topo.addWidget(self.contagem)
        lay.addLayout(topo)
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        corpo = QWidget()
        corpo.setObjectName("transparente")
        self.cartoes = QVBoxLayout(corpo)
        self.cartoes.setContentsMargins(0, 0, 4, 0)
        self.cartoes.setSpacing(8)
        self.cartoes.addStretch()
        area.setWidget(corpo)
        lay.addWidget(area, 1)

    def preencher(self, linhas, selecionado):
        while self.cartoes.count() > 1:
            it = self.cartoes.takeAt(0)
            w = it.widget()
            if w:
                w.hide()
                w.setParent(None)
                w.deleteLater()
        lista = []
        for o in linhas:
            c = CartaoOS(o, self.pagina)
            c.definir_selecionado(o["id"] == selecionado)
            self.cartoes.insertWidget(self.cartoes.count() - 1, c)
            lista.append(c)
        self.contagem.setText(str(len(linhas)))
        return lista

    def _alvo(self, ativo):
        self.setProperty("alvo", "true" if ativo else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def dragEnterEvent(self, e):
        if e.mimeData().hasFormat(MIME_OS):
            e.acceptProposedAction()
            self._alvo(True)

    def dragMoveEvent(self, e):
        if e.mimeData().hasFormat(MIME_OS):
            e.acceptProposedAction()

    def dragLeaveEvent(self, e):
        self._alvo(False)

    def dropEvent(self, e):
        self._alvo(False)
        if not e.mimeData().hasFormat(MIME_OS):
            return
        oid = int(bytes(e.mimeData().data(MIME_OS)).decode())
        e.acceptProposedAction()
        self.pagina.mover(oid, self.status)


class PaginaOS(QWidget):
    def __init__(self, banco: db.Banco, janela):
        super().__init__()
        self.banco, self.janela = banco, janela
        self.selecionada = None
        self.cartoes = {}
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 20)
        lay.setSpacing(14)
        lay.addLayout(
            linha(
                cabecalho(
                    "Ordens de serviço",
                    "Arraste os cartões entre as colunas para mudar o status. Dois cliques abrem a OS.",
                ),
                None,
                botao("Nova ordem de serviço", "primario", icone="mais", ao_clicar=self.nova),
            )
        )

        self.busca = campo_busca(
            "Buscar por nº da OS, cliente, equipamento, marca ou modelo... (a busca inclui as arquivadas)",
            self.atualizar,
        )
        self.ver_arquivadas = QCheckBox("Mostrar arquivadas")
        self.ver_arquivadas.setToolTip(
            f"OS entregues ou canceladas há mais de {db.DIAS_ARQUIVAR} dias ficam arquivadas: "
            "saem do quadro, mas continuam nas estatísticas."
        )
        self.ver_arquivadas.toggled.connect(self.atualizar)
        lay.addLayout(
            linha(
                self.busca,
                self.ver_arquivadas,
                botao("Pasta dos PDFs", icone="pasta", ao_clicar=lambda: abrir_arquivo(paths.ORCAMENTOS)),
            )
        )

        self.quadro = QScrollArea()
        self.quadro.setWidgetResizable(True)
        self.quadro.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        corpo = QWidget()
        corpo.setObjectName("conteudo")
        h = QHBoxLayout(corpo)
        h.setContentsMargins(0, 0, 0, 6)
        h.setSpacing(12)
        self.colunas = {}
        for s, cor in db.STATUS_OS:
            col = ColunaOS(s, cor, self)
            self.colunas[s] = col
            h.addWidget(col)
        h.addStretch()
        self.quadro.setWidget(corpo)
        lay.addWidget(self.quadro, 1)

        self.lbl_sel = rotulo("Nenhuma OS selecionada", "suave")
        self.btn_abrir = botao("Abrir / editar", icone="editar", ao_clicar=lambda: self.editar())
        self.btn_pdf = botao("Gerar PDF do orçamento", "sucesso", icone="pdf", ao_clicar=self._pdf)
        self.btn_email = botao(
            "E-mail",
            icone="email",
            dica="Enviar o orçamento (PDF) por e-mail ao cliente",
            ao_clicar=lambda: self._enviar(enviar_por_email),
        )
        self.btn_whats = botao(
            "WhatsApp",
            icone="whatsapp",
            dica="Abrir a conversa do cliente no WhatsApp com o resumo do orçamento e o PDF pronto para colar (Ctrl+V)",
            ao_clicar=lambda: self._enviar(enviar_por_whatsapp),
        )
        self.btn_nfse = botao(
            "Nota fiscal",
            icone="dinheiro",
            dica="Emitir ou ver a nota fiscal de serviço (NFS-e) desta OS",
            ao_clicar=lambda: self._nfse(),
        )
        self.btn_excluir = botao("Excluir", "perigo", icone="lixeira", ao_clicar=self.excluir)
        lay.addLayout(
            linha(
                self.lbl_sel,
                None,
                self.btn_abrir,
                self.btn_pdf,
                self.btn_email,
                self.btn_whats,
                self.btn_nfse,
                self.btn_excluir,
            )
        )
        self._atualizar_botoes()

    # ------------------------------------------------------------------
    def atualizar(self, *_):
        incluir_arq = self.ver_arquivadas.isChecked() or bool(self.busca.text().strip())
        dados = self.banco.listar_os(self.busca.text(), arquivadas=incluir_arq)
        n_arq = self.banco.contar_arquivadas()
        self.ver_arquivadas.setText(f"Mostrar arquivadas ({n_arq})")
        por_status = {s: [] for s, _ in db.STATUS_OS}
        for o in dados:
            por_status.setdefault(o["status"], []).append(o)
        ids = {o["id"] for o in dados}
        if self.selecionada not in ids:
            self.selecionada = None
        self.cartoes = {}
        try:
            self.com_nota = nfse.os_com_nota(self.banco)
        except Exception:  # noqa: BLE001
            self.com_nota = set()
        for s, col in self.colunas.items():
            for c in col.preencher(por_status.get(s, []), self.selecionada):
                self.cartoes[c.oid] = c
        self._atualizar_botoes()

    def _atualizar_botoes(self):
        tem = self.selecionada is not None
        for b in (self.btn_abrir, self.btn_pdf, self.btn_email, self.btn_whats, self.btn_nfse, self.btn_excluir):
            b.setEnabled(tem)
        if tem:
            o = self.banco.obter_os(self.selecionada)
            cli = self.banco.obter_cliente(o["cliente_id"]) if o["cliente_id"] else None
            self.lbl_sel.setText(
                f"Selecionada: OS {db.numero_os(o['id'])} — {cli['nome'] if cli else ''} ({o['status']})"
            )
        else:
            self.lbl_sel.setText("Clique num cartão para selecionar. Botão direito mostra mais opções.")

    def selecionar(self, oid):
        if self.selecionada in self.cartoes:
            self.cartoes[self.selecionada].definir_selecionado(False)
        self.selecionada = oid
        if oid in self.cartoes:
            self.cartoes[oid].definir_selecionado(True)
        self._atualizar_botoes()

    def mover(self, oid, status):
        o = self.banco.obter_os(oid)
        if not o or o["status"] == status:
            return
        self.banco.alterar_status_os(oid, status, f"Movida no quadro: '{o['status']}' → '{status}'")
        self.selecionada = oid
        talvez_baixar_estoque(self.banco, oid, self)
        self.atualizar()

    def menu_os(self, oid, pos_global):
        menu = QMenu(self)
        menu.addAction(icone("editar"), "Abrir / editar", lambda: self.editar(oid=oid))
        menu.addAction(icone("pdf"), "Gerar PDF do orçamento", lambda: gerar_e_mostrar_pdf(self.banco, oid, self))
        menu.addAction(icone("email"), "Enviar orçamento por e-mail", lambda: self._enviar(enviar_por_email, oid))
        menu.addAction(
            icone("whatsapp"), "Enviar orçamento pelo WhatsApp", lambda: self._enviar(enviar_por_whatsapp, oid)
        )
        menu.addAction(icone("dinheiro"), "Nota fiscal (NFS-e)", lambda: self._nfse(oid))
        sub = menu.addMenu(icone("status"), "Mover para")
        atual = self.banco.obter_os(oid)["status"]
        for s, cor in db.STATUS_OS:
            a = QAction(icone_cor(cor), s, sub)
            a.setEnabled(s != atual)
            a.triggered.connect(lambda _=False, st=s: self.mover(oid, st))
            sub.addAction(a)
        menu.addSeparator()
        menu.addAction(icone("lixeira", theme.PERIGO), "Excluir", lambda: self.excluir(oid))
        menu.exec(pos_global)

    def nova(self, cliente_id=None):
        d = OSDialog(self.banco, parent=self, cliente_id=cliente_id)
        if d.exec():
            self.selecionada = d.oid
            self.atualizar()
            return d.oid

    def editar(self, *_, oid=None):
        oid = oid or self.selecionada
        if oid and OSDialog(self.banco, oid, self).exec():
            self.selecionada = oid
            self.atualizar()

    def _pdf(self):
        if self.selecionada:
            gerar_e_mostrar_pdf(self.banco, self.selecionada, self)

    def _nfse(self, oid=None):
        oid = oid or self.selecionada
        if oid and abrir_nfse_da_os(self.banco, oid, self):
            self.selecionada = oid
            self.atualizar()

    def _enviar(self, funcao, oid=None):
        oid = oid or self.selecionada
        if oid:
            funcao(self.banco, oid, self)

    def excluir(self, oid=None):
        oid = oid or self.selecionada
        if oid and confirmar(
            self, "Excluir OS", f"Excluir a ordem de serviço Nº {db.numero_os(oid)}?\nEssa ação não pode ser desfeita."
        ):
            self.banco.excluir_os(oid)
            self.selecionada = None
            self.atualizar()
