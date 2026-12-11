"""Estatísticas mensais e anuais: ordens de serviço, uso de peças, vendas e ganhos."""

from datetime import date

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor, QFont
from PySide6.QtWidgets import QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QScrollArea, QVBoxLayout, QWidget

from .. import db
from . import theme
from .icones import pixmap
from .widgets import Cartao, Tabela, cabecalho, linha, moeda, numero, rotulo, secao

MESES = [
    "Janeiro",
    "Fevereiro",
    "Março",
    "Abril",
    "Maio",
    "Junho",
    "Julho",
    "Agosto",
    "Setembro",
    "Outubro",
    "Novembro",
    "Dezembro",
]
MESES_CURTOS = ["Jan", "Fev", "Mar", "Abr", "Mai", "Jun", "Jul", "Ago", "Set", "Out", "Nov", "Dez"]


def periodo_mes(ano, mes):
    ini = f"{ano}-{mes:02d}-01"
    fim = f"{ano + 1}-01-01" if mes == 12 else f"{ano}-{mes + 1:02d}-01"
    return ini, fim


def periodo_ano(ano):
    return f"{ano}-01-01", f"{ano + 1}-01-01"


def porcentagem(parte, todo) -> str:
    if not todo:
        return "—"
    return f"{parte / todo * 100:.1f}%".replace(".", ",")


class Indicador(QFrame):
    """Cartão pequeno com ícone, valor grande e rótulo."""

    def __init__(self, icone, rotulo_txt, cor):
        super().__init__()
        self.setObjectName("cartaoResumo")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        ic = QLabel()
        ic.setFixedSize(46, 46)
        ic.setAlignment(Qt.AlignCenter)
        ic.setPixmap(pixmap(icone, cor, 22, 1.8))
        c = QColor(cor)
        ic.setStyleSheet(f"background: rgba({c.red()},{c.green()},{c.blue()},0.10); border-radius:12px;")
        lay.addWidget(ic, 0, Qt.AlignVCenter)
        col = QVBoxLayout()
        col.setSpacing(0)
        self.valor = rotulo("0", "resumoValor")
        self.valor.setStyleSheet("font-size: 18pt;")
        col.addWidget(self.valor)
        col.addWidget(rotulo(rotulo_txt, "resumoRotulo"))
        self.detalhe = rotulo("", "suave")
        self.detalhe.setStyleSheet("font-size: 8.5pt;")
        col.addWidget(self.detalhe)
        lay.addLayout(col, 1)

    def definir(self, valor, detalhe="", cor=None):
        self.valor.setText(str(valor))
        self.valor.setStyleSheet(f"font-size: 18pt; color: {cor or theme.TEXTO};")
        self.detalhe.setText(detalhe)
        self.detalhe.setVisible(bool(detalhe))


class PaginaEstatisticas(QWidget):
    def __init__(self, banco: db.Banco, janela):
        super().__init__()
        self.banco, self.janela = banco, janela
        externo = QVBoxLayout(self)
        externo.setContentsMargins(0, 0, 0, 0)
        rolagem = QScrollArea()
        rolagem.setWidgetResizable(True)
        corpo = QWidget()
        corpo.setObjectName("conteudo")
        rolagem.setWidget(corpo)
        externo.addWidget(rolagem)

        lay = QVBoxLayout(corpo)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(16)
        lay.addWidget(
            cabecalho("Estatísticas", "Ordens de serviço, uso de peças, vendas e ganhos — por mês ou por ano.")
        )

        # ------------------------------------------------------- filtros
        self.modo = QComboBox()
        self.modo.addItems(["Mensal", "Anual"])
        self.mes = QComboBox()
        self.mes.addItems(MESES)
        self.mes.setCurrentIndex(date.today().month - 1)
        self.mes.setMinimumWidth(130)
        self.ano = QComboBox()
        self.ano.setMinimumWidth(90)
        self.cliente = QComboBox()
        self.cliente.setMinimumWidth(260)
        self.lbl_mes = rotulo("Mês:", "rotuloCampo")
        for w in (self.modo, self.mes, self.ano, self.cliente):
            w.currentIndexChanged.connect(self._calcular)
        self.modo.currentIndexChanged.connect(self._modo_mudou)
        filtros = Cartao(margem=12)
        filtros.lay.addLayout(
            linha(
                rotulo("Visão:", "rotuloCampo"),
                self.modo,
                self.lbl_mes,
                self.mes,
                rotulo("Ano:", "rotuloCampo"),
                self.ano,
                rotulo("Cliente:", "rotuloCampo"),
                self.cliente,
                None,
                espaco=10,
            )
        )
        lay.addWidget(filtros)
        self.lbl_periodo = rotulo("", "secao")
        lay.addWidget(self.lbl_periodo)

        # ------------------------------------------ 1. ordens de serviço
        c_os = Cartao()
        c_os.lay.addWidget(secao("Ordens de serviço", "os"))
        g = QGridLayout()
        g.setSpacing(12)
        self.i_criadas = Indicador("os", "OS criadas (data de entrada)", theme.ESCURO)
        self.i_concluidas = Indicador("ok", "OS concluídas", theme.SUCESSO)
        self.i_canceladas = Indicador("lixeira", "OS canceladas", theme.PERIGO)
        for i, w in enumerate((self.i_criadas, self.i_concluidas, self.i_canceladas)):
            g.addWidget(w, 0, i)
        c_os.lay.addLayout(g)
        lay.addWidget(c_os)

        # ------------------------------------------------------ 4. ganhos
        c_fin = Cartao()
        c_fin.lay.addWidget(secao("Ganhos em reais", "dinheiro"))
        g = QGridLayout()
        g.setSpacing(12)
        self.i_bruto = Indicador("dinheiro", "Valor bruto (faturamento)", theme.ESCURO)
        self.i_custo = Indicador("estoque", "Custo das peças e produtos", theme.ALERTA)
        self.i_liquido = Indicador("ok", "Valor líquido (bruto − custo)", theme.SUCESSO)
        for i, w in enumerate((self.i_bruto, self.i_custo, self.i_liquido)):
            g.addWidget(w, 0, i)
        c_fin.lay.addLayout(g)
        d = rotulo(
            "Conta OS concluídas (pela data de conclusão) e vendas concluídas (pela data da venda). O custo usa o "
            "preço de custo das peças/produtos; mão de obra e serviços avulsos entram sem custo. Despesas fixas, "
            "impostos e taxas não estão incluídos.",
            "dica",
        )
        d.setWordWrap(True)
        c_fin.lay.addWidget(d)
        lay.addWidget(c_fin)

        # ------------------------------------- 2. peças  |  3. vendas
        meio = QHBoxLayout()
        meio.setSpacing(14)
        c_pecas = Cartao()
        c_pecas.lay.addWidget(secao("Uso de peças do estoque", "componente"))
        self.t_pecas = Tabela(["Peça / componente", "Usada em OS", "Vendida", "Total", "Estoque"], esticar=0)
        self.t_pecas.setMinimumHeight(330)
        self.t_pecas.itemSelectionChanged.connect(self._peca_selecionada)
        c_pecas.lay.addWidget(self.t_pecas, 1)
        self.lbl_peca_mes = rotulo("Clique numa peça para ver o uso mês a mês no ano.", "dica")
        self.lbl_peca_mes.setWordWrap(True)
        self.lbl_peca_mes.setTextFormat(Qt.RichText)
        c_pecas.lay.addWidget(self.lbl_peca_mes)
        meio.addWidget(c_pecas, 1)

        c_vendas = Cartao()
        c_vendas.lay.addWidget(secao("Vendas", "venda"))
        gv = QGridLayout()
        gv.setSpacing(10)
        self.i_vendas = Indicador("venda", "Vendas concluídas", theme.PRIMARIA)
        self.i_prod_vend = Indicador("produto", "Produtos vendidos", theme.ESCURO)
        self.i_pecas_vend = Indicador("componente", "Peças vendidas", theme.ESCURO)
        gv.addWidget(self.i_vendas, 0, 0, 1, 2)
        gv.addWidget(self.i_prod_vend, 1, 0)
        gv.addWidget(self.i_pecas_vend, 1, 1)
        c_vendas.lay.addLayout(gv)
        self.t_vendidos = Tabela(["Item", "Tipo", "Qtd", "Total"], esticar=0)
        self.t_vendidos.setMinimumHeight(200)
        c_vendas.lay.addWidget(self.t_vendidos, 1)
        meio.addWidget(c_vendas, 1)
        lay.addLayout(meio)

        # --------------------------------------------------- mês a mês
        c_ano = Cartao()
        self.sec_ano = rotulo("", "secao")
        c_ano.lay.addWidget(self.sec_ano)
        self.t_ano = Tabela(
            ["Mês", "OS criadas", "OS concluídas", "OS canceladas", "Vendas", "Valor bruto", "Custo", "Valor líquido"],
            esticar=0,
        )
        self.t_ano.verticalHeader().setDefaultSectionSize(34)
        self.t_ano.setMinimumHeight(14 * 34 + 44)
        c_ano.lay.addWidget(self.t_ano)
        lay.addWidget(c_ano)
        lay.addStretch()

        self._modo_mudou()

    # ------------------------------------------------------------------
    def atualizar(self):
        """Chamado ao abrir a página: recarrega listas de anos e clientes mantendo a seleção."""
        for w in (self.modo, self.mes, self.ano, self.cliente):
            w.blockSignals(True)
        ano_atual = self.ano.currentData() or date.today().year
        self.ano.clear()
        for a in self.banco.anos_com_dados():
            self.ano.addItem(str(a), a)
        i = self.ano.findData(ano_atual)
        self.ano.setCurrentIndex(i if i >= 0 else 0)
        cli_atual = self.cliente.currentData()
        self.cliente.clear()
        self.cliente.addItem("Todos os clientes", None)
        for c in self.banco.listar_clientes():
            self.cliente.addItem(c["nome"], c["id"])
        i = self.cliente.findData(cli_atual)
        self.cliente.setCurrentIndex(i if i >= 0 else 0)
        for w in (self.modo, self.mes, self.ano, self.cliente):
            w.blockSignals(False)
        self._calcular()

    def _modo_mudou(self, *_):
        mensal = self.modo.currentText() == "Mensal"
        self.mes.setVisible(mensal)
        self.lbl_mes.setVisible(mensal)

    def _periodo(self):
        ano = self.ano.currentData() or date.today().year
        if self.modo.currentText() == "Mensal":
            mes = self.mes.currentIndex() + 1
            return ano, mes, *periodo_mes(ano, mes)
        return ano, None, *periodo_ano(ano)

    def _calcular(self, *_):
        if self.ano.count() == 0:
            return
        ano, mes, ini, fim = self._periodo()
        cli = self.cliente.currentData()
        nome_cli = f" · {self.cliente.currentText()}" if cli else ""
        self.lbl_periodo.setText((f"{MESES[mes - 1]} de {ano}" if mes else f"Ano de {ano}") + nome_cli)

        # 1. OS
        o = self.banco.estat_os(ini, fim, cli)
        self.i_criadas.definir(o["criadas"])
        self.i_concluidas.definir(
            o["concluidas"], f"{porcentagem(o['concluidas'], o['criadas'])} das criadas" if o["criadas"] else ""
        )
        self.i_canceladas.definir(
            o["canceladas"], f"{porcentagem(o['canceladas'], o['criadas'])} das criadas" if o["criadas"] else ""
        )

        # 4. ganhos
        f = self.banco.estat_financeiro(ini, fim, cli)
        self.i_bruto.definir(moeda(f["bruto"]), f"OS: {moeda(f['os_bruto'])}  ·  Vendas: {moeda(f['vendas_bruto'])}")
        self.i_custo.definir(moeda(f["custo"]), f"OS: {moeda(f['os_custo'])}  ·  Vendas: {moeda(f['vendas_custo'])}")
        self.i_liquido.definir(
            moeda(f["liquido"]),
            f"Margem: {porcentagem(f['liquido'], f['bruto'])}",
            theme.SUCESSO if f["liquido"] >= 0 else theme.PERIGO,
        )

        # 3. vendas
        self.i_vendas.definir(f["n_vendas"])
        self.i_prod_vend.definir(numero(f["qtd_produtos"]))
        self.i_pecas_vend.definir(numero(f["qtd_pecas"]))
        vend = self.banco.estat_itens_vendidos(ini, fim, cli)
        self.t_vendidos.preencher(
            [[v["descricao"], v["tipo"], f"{numero(v['qtd'])} {v['unidade'] or ''}", moeda(v["total"])] for v in vend],
            list(range(len(vend))),
            alinhar_direita=(2, 3),
        )

        # 2. peças
        pecas = self.banco.estat_uso_pecas(ini, fim, cli)
        self.t_pecas.preencher(
            [
                [
                    p["nome"],
                    numero(p["qtd_os"]),
                    numero(p["qtd_venda"]),
                    f"{numero(p['total'])} {p['unidade'] or ''}",
                    numero(p["estoque"]),
                ]
                for p in pecas
            ],
            [p["id"] for p in pecas],
            alinhar_direita=(1, 2, 3, 4),
        )
        self.lbl_peca_mes.setText(
            "Clique numa peça para ver o uso mês a mês no ano."
            if pecas
            else "Nenhuma peça do estoque foi usada ou vendida neste período."
        )

        # mês a mês
        self._preencher_ano(ano, cli, mes)

    def _preencher_ano(self, ano, cli, mes_destaque):
        self.sec_ano.setText(f"Mês a mês — {ano}")
        linhas, tot = [], [0, 0, 0, 0, 0.0, 0.0, 0.0]
        for m in range(1, 13):
            ini, fim = periodo_mes(ano, m)
            o = self.banco.estat_os(ini, fim, cli)
            f = self.banco.estat_financeiro(ini, fim, cli)
            vals = [o["criadas"], o["concluidas"], o["canceladas"], f["n_vendas"], f["bruto"], f["custo"], f["liquido"]]
            tot = [a + b for a, b in zip(tot, vals)]
            linhas.append([MESES[m - 1], *vals[:4], moeda(vals[4]), moeda(vals[5]), moeda(vals[6])])
        linhas.append(["Total do ano", *tot[:4], moeda(tot[4]), moeda(tot[5]), moeda(tot[6])])
        cores = {}
        for r in range(13):
            liquido = tot[6] if r == 12 else None
            if liquido is not None and liquido < 0:
                cores[(r, 7)] = theme.PERIGO
        self.t_ano.preencher(linhas, list(range(13)), alinhar_direita=tuple(range(1, 8)), cores=cores)
        negrito = QFont(self.t_ano.font())
        negrito.setBold(True)
        for c in range(8):
            it = self.t_ano.item(12, c)
            it.setFont(negrito)
            if mes_destaque:
                self.t_ano.item(mes_destaque - 1, c).setBackground(QBrush(QColor(theme.PRIMARIA_CLARA)))

    def _peca_selecionada(self):
        cid = self.t_pecas.id_selecionado()
        if not cid:
            return
        ano = self.ano.currentData() or date.today().year
        c = self.banco.obter_componente(cid)
        meses = self.banco.uso_peca_por_mes(cid, ano, self.cliente.currentData())
        partes = [
            (f"<b>{MESES_CURTOS[i]}: {numero(v)}</b>" if v else f"{MESES_CURTOS[i]}: 0") for i, v in enumerate(meses)
        ]
        self.lbl_peca_mes.setText(
            f"<b>{c['nome']}</b> em {ano} (total {numero(sum(meses))} {c['unidade'] or ''}):<br>" + "  ·  ".join(partes)
        )
