"""Tela de componentes / peças (itens que formam os produtos)."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QInputDialog,
    QLineEdit,
    QListWidget,
    QPlainTextEdit,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from .. import db
from . import theme
from .widgets import (
    Cartao,
    Tabela,
    aviso,
    botao,
    cabecalho,
    campo_busca,
    campo_moeda,
    campo_qtd,
    combo_editavel,
    confirmar,
    linha,
    moeda,
    numero,
    rotulo,
    secao,
)


class ComponenteDialog(QDialog):
    def __init__(self, banco: db.Banco, cid=None, parent=None):
        super().__init__(parent)
        self.banco, self.cid = banco, cid
        self.setWindowTitle("Editar componente" if cid else "Novo componente")
        self.setMinimumWidth(560)
        lay = QVBoxLayout(self)
        lay.addWidget(rotulo("Editar componente" if cid else "Novo componente / peça", "titulo"))
        lay.addWidget(
            rotulo(
                "Peças como induzido, rolamento, selo mecânico, capacitor... "
                "Um componente pode ser usado em vários produtos.",
                "subtitulo",
            )
        )
        cartao = Cartao()
        form = QFormLayout()
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignRight)
        self.nome = QLineEdit()
        self.nome.setPlaceholderText("Ex.: Induzido 1/2 CV")
        self.codigo = QLineEdit()
        self.codigo.setPlaceholderText("Código interno ou do fabricante")
        self.tipo = combo_editavel(banco.tipos_componente_em_uso())
        self.especificacao = QPlainTextEdit()
        self.especificacao.setPlaceholderText(
            "Particularidades: medidas, nº de espiras, bitola do fio, "
            "referência do rolamento (ex.: 6202-2RS), tensão..."
        )
        self.especificacao.setFixedHeight(80)
        self.fabricante = QLineEdit()
        self.unidade = QComboBox()
        self.unidade.addItems(db.UNIDADES)
        self.unidade.setEditable(True)
        self.custo = campo_moeda()
        self.venda = campo_moeda()
        self.qtd = campo_qtd(2)
        self.minimo = campo_qtd(2)
        self.local = QLineEdit()
        self.local.setPlaceholderText("Ex.: Prateleira B3, gaveta 2")
        form.addRow("Nome *", self.nome)
        form.addRow("Código", self.codigo)
        form.addRow("Tipo", self.tipo)
        form.addRow("Especificação", self.especificacao)
        form.addRow("Fabricante", self.fabricante)
        form.addRow("Unidade", self.unidade)
        form.addRow("Preço de custo", self.custo)
        form.addRow("Preço de venda", self.venda)
        form.addRow("Quantidade em estoque", self.qtd)
        form.addRow("Estoque mínimo (alerta)", self.minimo)
        form.addRow("Localização", self.local)
        cartao.lay.addLayout(form)
        lay.addWidget(cartao)
        botoes = QDialogButtonBox()
        botoes.addButton(botao("Cancelar", ao_clicar=self.reject), QDialogButtonBox.RejectRole)
        botoes.addButton(
            botao("Salvar", "primario", ao_clicar=self._salvar, icone="salvar"), QDialogButtonBox.AcceptRole
        )
        lay.addWidget(botoes)
        if cid:
            c = banco.obter_componente(cid)
            self.nome.setText(c["nome"] or "")
            self.codigo.setText(c["codigo"] or "")
            self.tipo.setCurrentText(c["tipo"] or "")
            self.especificacao.setPlainText(c["especificacao"] or "")
            self.fabricante.setText(c["fabricante"] or "")
            self.unidade.setCurrentText(c["unidade"] or "un")
            self.custo.setValue(c["preco_custo"] or 0)
            self.venda.setValue(c["preco_venda"] or 0)
            self.qtd.setValue(c["quantidade"] or 0)
            self.minimo.setValue(c["estoque_minimo"] or 0)
            self.local.setText(c["localizacao"] or "")

    def _salvar(self):
        if not self.nome.text().strip():
            aviso(self, "Campo obrigatório", "Informe o nome do componente.")
            return
        dados = dict(
            nome=self.nome.text().strip(),
            codigo=self.codigo.text().strip(),
            tipo=self.tipo.currentText().strip(),
            especificacao=self.especificacao.toPlainText().strip(),
            fabricante=self.fabricante.text().strip(),
            unidade=self.unidade.currentText().strip() or "un",
            preco_custo=self.custo.value(),
            preco_venda=self.venda.value(),
            quantidade=self.qtd.value(),
            estoque_minimo=self.minimo.value(),
            localizacao=self.local.text().strip(),
        )
        self.cid = self.banco.salvar_componente(dados, self.cid)
        self.accept()


class SeletorComponente(QDialog):
    """Escolhe um componente já cadastrado (ou cria um novo) e informa quantidade."""

    def __init__(self, banco: db.Banco, titulo="Adicionar componente", com_obs=True, parent=None):
        super().__init__(parent)
        self.banco = banco
        self.setWindowTitle(titulo)
        self.resize(820, 560)
        lay = QVBoxLayout(self)
        lay.addWidget(rotulo(titulo, "titulo"))
        self.busca = campo_busca("Buscar por nome, código, especificação...", self._carregar)
        lay.addLayout(linha(self.busca, botao("Cadastrar novo componente", ao_clicar=self._novo, icone="mais")))
        self.tabela = Tabela(["Código", "Componente", "Tipo", "Estoque", "Preço venda", "Usado em"], esticar=1)
        self.tabela.doubleClicked.connect(self._ok)
        lay.addWidget(self.tabela, 1)
        form = QFormLayout()
        self.qtd = campo_qtd(2)
        self.qtd.setMinimum(0.01)
        self.qtd.setValue(1)
        form.addRow("Quantidade", self.qtd)
        self.obs = QLineEdit()
        self.obs.setPlaceholderText("Ex.: item nº 12 da ficha explodida, lado do ventilador...")
        if com_obs:
            form.addRow("Observação / posição", self.obs)
        lay.addLayout(form)
        lay.addLayout(
            linha(None, botao("Cancelar", ao_clicar=self.reject), botao("Adicionar", "primario", ao_clicar=self._ok))
        )
        self.componente_id = None
        self._carregar()

    def _carregar(self, *_):
        dados = self.banco.listar_componentes(self.busca.text())
        self.tabela.preencher(
            [
                [
                    c["codigo"],
                    c["nome"],
                    c["tipo"],
                    f"{numero(c['quantidade'])} {c['unidade'] or ''}",
                    moeda(c["preco_venda"]),
                    f"{c['n_produtos']} produto(s)",
                ]
                for c in dados
            ],
            [c["id"] for c in dados],
            alinhar_direita=(3, 4),
        )
        if dados:
            self.tabela.selectRow(0)

    def _novo(self):
        d = ComponenteDialog(self.banco, parent=self)
        if d.exec():
            self._carregar()
            self.tabela.selecionar_id(d.cid)

    def _ok(self, *_):
        cid = self.tabela.id_selecionado()
        if not cid:
            aviso(self, "Selecione", "Selecione um componente na lista.")
            return
        self.componente_id = cid
        self.accept()


class PaginaComponentes(QWidget):
    def __init__(self, banco: db.Banco, janela):
        super().__init__()
        self.banco, self.janela = banco, janela
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(14)
        lay.addLayout(
            linha(
                cabecalho(
                    "Componentes e peças",
                    "Itens que formam os produtos. O mesmo item pode ser compartilhado entre modelos.",
                ),
                None,
                botao("Novo componente", "primario", ao_clicar=self.novo, icone="mais"),
            )
        )

        self.busca = campo_busca("Buscar componente por nome, código, especificação ou fabricante...", self.atualizar)
        self.tipo = QComboBox()
        self.tipo.setMinimumWidth(200)
        self.tipo.currentIndexChanged.connect(self.atualizar)
        self.so_baixo = QCheckBox("Só estoque baixo")
        self.so_baixo.toggled.connect(self.atualizar)
        lay.addLayout(linha(self.busca, self.tipo, self.so_baixo))

        split = QSplitter(Qt.Horizontal)
        split.setHandleWidth(18)
        split.setChildrenCollapsible(False)
        esquerda = QWidget()
        le = QVBoxLayout(esquerda)
        le.setContentsMargins(0, 0, 0, 0)
        self.tabela = Tabela(
            ["Código", "Componente", "Tipo", "Estoque", "Mínimo", "Preço venda", "Usado em"], esticar=1
        )
        self.tabela.itemSelectionChanged.connect(self._detalhe)
        self.tabela.doubleClicked.connect(self.editar)
        le.addWidget(self.tabela)
        le.addLayout(
            linha(
                botao("Editar", ao_clicar=self.editar, icone="editar"),
                botao("Entrada no estoque", "sucesso", ao_clicar=lambda: self._movimentar(1), icone="entrada"),
                botao("Saída do estoque", ao_clicar=lambda: self._movimentar(-1), icone="saida"),
                None,
                botao("Excluir", "perigo", ao_clicar=self.excluir, icone="lixeira"),
            )
        )
        split.addWidget(esquerda)

        self.painel = Cartao()
        self.painel.setMinimumWidth(320)
        self.d_nome = rotulo("Selecione um componente", "secao")
        self.d_nome.setWordWrap(True)
        self.d_tipo = rotulo("", "chip")
        self.d_info = rotulo("", "suave")
        self.d_info.setWordWrap(True)
        self.d_info.setTextFormat(Qt.RichText)
        self.painel.lay.addWidget(self.d_nome)
        self.painel.lay.addLayout(linha(self.d_tipo, esticar_fim=True))
        self.painel.lay.addWidget(self.d_info)
        self.painel.lay.addWidget(secao("Produtos que usam este componente", "link"))
        self.lista_produtos = QListWidget()
        self.painel.lay.addWidget(self.lista_produtos, 1)
        split.addWidget(self.painel)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 1)
        lay.addWidget(split, 1)

    def atualizar(self, *_):
        tipo_atual = self.tipo.currentData()
        self.tipo.blockSignals(True)
        self.tipo.clear()
        self.tipo.addItem("Todos os tipos", None)
        for t in self.banco.tipos_componente_em_uso():
            self.tipo.addItem(t, t)
        i = self.tipo.findData(tipo_atual)
        self.tipo.setCurrentIndex(max(i, 0))
        self.tipo.blockSignals(False)

        sel = self.tabela.id_selecionado()
        dados = self.banco.listar_componentes(self.busca.text(), self.tipo.currentData(), self.so_baixo.isChecked())
        cores = {}
        for r, c in enumerate(dados):
            if (c["quantidade"] or 0) <= (c["estoque_minimo"] or 0):
                cores[(r, 3)] = theme.PERIGO
        self.tabela.preencher(
            [
                [
                    c["codigo"],
                    c["nome"],
                    c["tipo"],
                    f"{numero(c['quantidade'])} {c['unidade'] or ''}",
                    numero(c["estoque_minimo"]),
                    moeda(c["preco_venda"]),
                    f"{c['n_produtos']} produto(s)",
                ]
                for c in dados
            ],
            [c["id"] for c in dados],
            alinhar_direita=(3, 4, 5),
            cores=cores,
        )
        if sel:
            self.tabela.selecionar_id(sel)
        elif dados:
            self.tabela.selectRow(0)
        self._detalhe()

    def _detalhe(self):
        cid = self.tabela.id_selecionado()
        self.lista_produtos.clear()
        if not cid:
            self.d_nome.setText("Selecione um componente")
            self.d_tipo.hide()
            self.d_info.setText("")
            return
        c = self.banco.obter_componente(cid)
        self.d_nome.setText(c["nome"])
        self.d_tipo.setText(c["tipo"] or "Sem tipo")
        self.d_tipo.show()
        baixo = (c["quantidade"] or 0) <= (c["estoque_minimo"] or 0)
        cor = theme.PERIGO if baixo else theme.SUCESSO
        partes = [
            f"<b>Estoque:</b> <span style='color:{cor}; font-weight:700'>{numero(c['quantidade'])} {c['unidade'] or ''}</span>"
            + (" (abaixo do mínimo)" if baixo else ""),
            f"<b>Código:</b> {c['codigo'] or '—'}",
            f"<b>Fabricante:</b> {c['fabricante'] or '—'}",
            f"<b>Custo:</b> {moeda(c['preco_custo'])} &nbsp; <b>Venda:</b> {moeda(c['preco_venda'])}",
            f"<b>Localização:</b> {c['localizacao'] or '—'}",
        ]
        if c["especificacao"]:
            partes.append(f"<b>Especificação:</b><br>{c['especificacao'].replace(chr(10), '<br>')}")
        self.d_info.setText("<br>".join(partes))
        prods = self.banco.produtos_do_componente(cid)
        for p in prods:
            extra = f" — {p['observacao']}" if p["observacao"] else ""
            self.lista_produtos.addItem(f"{p['nome']}  ({numero(p['qtd_no_produto'])}x){extra}")
        if not prods:
            self.lista_produtos.addItem("Ainda não está ligado a nenhum produto.")

    def novo(self):
        d = ComponenteDialog(self.banco, parent=self)
        if d.exec():
            self.atualizar()
            self.tabela.selecionar_id(d.cid)

    def editar(self, *_):
        cid = self.tabela.id_selecionado()
        if cid and ComponenteDialog(self.banco, cid, self).exec():
            self.atualizar()

    def _movimentar(self, sinal):
        cid = self.tabela.id_selecionado()
        if not cid:
            return
        c = self.banco.obter_componente(cid)
        acao = "Entrada" if sinal > 0 else "Saída"
        v, ok = QInputDialog.getDouble(
            self, f"{acao} de estoque", f"{acao} de quantas unidades de\n“{c['nome']}”?", 1, 0.01, 999999, 2
        )
        if ok:
            self.banco.ajustar_estoque_componente(cid, sinal * v)
            self.atualizar()

    def excluir(self):
        cid = self.tabela.id_selecionado()
        if not cid:
            return
        c = self.banco.obter_componente(cid)
        n = len(self.banco.produtos_do_componente(cid))
        msg = f"Excluir o componente “{c['nome']}”?"
        if n:
            msg += f"\n\nEle está ligado a {n} produto(s) e será removido deles."
        if confirmar(self, "Excluir componente", msg):
            self.banco.excluir_componente(cid)
            self.atualizar()
