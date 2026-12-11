"""Tela de clientes recorrentes."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QFormLayout, QLineEdit, QPlainTextEdit, QSplitter, QVBoxLayout, QWidget

from .. import db
from .widgets import (
    Cartao,
    StatusDelegate,
    Tabela,
    aviso,
    botao,
    cabecalho,
    campo_busca,
    confirmar,
    linha,
    moeda,
    rotulo,
    secao,
)


class ClienteDialog(QDialog):
    def __init__(self, banco: db.Banco, cid=None, parent=None, nome_inicial=""):
        super().__init__(parent)
        self.banco, self.cid = banco, cid
        self.setWindowTitle("Editar cliente" if cid else "Novo cliente")
        self.setMinimumWidth(540)
        lay = QVBoxLayout(self)
        lay.addWidget(rotulo("Editar cliente" if cid else "Novo cliente", "titulo"))
        cartao = Cartao()
        form = QFormLayout()
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignRight)
        self.campos = {}
        for chave, texto, ph in [
            ("nome", "Nome *", "Nome completo ou razão social"),
            ("documento", "CPF / CNPJ", ""),
            ("ie", "Inscrição estadual", "Somente para empresas"),
            ("telefone", "Telefone", "(00) 0000-0000"),
            ("whatsapp", "WhatsApp", "(00) 00000-0000"),
            ("email", "E-mails", "Pode colocar vários, separados por ; (ponto e vírgula)"),
            ("endereco", "Endereço", "Rua, número, complemento"),
            ("bairro", "Bairro", ""),
            ("cidade", "Cidade / UF", "Ex.: Magé - RJ"),
            ("cep", "CEP", "00.000-000"),
        ]:
            e = QLineEdit()
            e.setPlaceholderText(ph)
            self.campos[chave] = e
            form.addRow(texto, e)
        self.obs = QPlainTextEdit()
        self.obs.setFixedHeight(70)
        self.obs.setPlaceholderText("Observações (ex.: cliente de condomínio, prefere contato por WhatsApp)")
        form.addRow("Observações", self.obs)
        cartao.lay.addLayout(form)
        lay.addWidget(cartao)
        lay.addLayout(
            linha(
                None,
                botao("Cancelar", ao_clicar=self.reject),
                botao("Salvar", "primario", ao_clicar=self._salvar, icone="salvar"),
            )
        )
        self.campos["nome"].setText(nome_inicial)
        if cid:
            c = banco.obter_cliente(cid)
            for k, e in self.campos.items():
                e.setText(c[k] or "")
            self.obs.setPlainText(c["observacoes"] or "")

    def _salvar(self):
        if not self.campos["nome"].text().strip():
            aviso(self, "Campo obrigatório", "Informe o nome do cliente.")
            return
        dados = {k: e.text().strip() for k, e in self.campos.items()}
        dados["observacoes"] = self.obs.toPlainText().strip()
        self.cid = self.banco.salvar_cliente(dados, self.cid)
        self.accept()


class PaginaClientes(QWidget):
    def __init__(self, banco: db.Banco, janela):
        super().__init__()
        self.banco, self.janela = banco, janela
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(14)
        lay.addLayout(
            linha(
                cabecalho("Clientes", "Cadastre clientes recorrentes para agilizar ordens de serviço e orçamentos."),
                None,
                botao("Novo cliente", "primario", ao_clicar=self.novo, icone="mais"),
            )
        )
        self.busca = campo_busca("Buscar por nome, telefone, CPF/CNPJ ou cidade...", self.atualizar)
        lay.addWidget(self.busca)
        split = QSplitter(Qt.Horizontal)
        split.setHandleWidth(18)
        split.setChildrenCollapsible(False)
        esq = QWidget()
        le = QVBoxLayout(esq)
        le.setContentsMargins(0, 0, 0, 0)
        self.tabela = Tabela(["Nome", "Telefone", "WhatsApp", "Cidade", "OS"], esticar=0)
        self.tabela.itemSelectionChanged.connect(self._detalhe)
        self.tabela.doubleClicked.connect(self.editar)
        le.addWidget(self.tabela)
        le.addLayout(
            linha(
                botao("Editar", ao_clicar=self.editar, icone="editar"),
                botao("Nova OS para este cliente", "sucesso", ao_clicar=self._nova_os, icone="os"),
                None,
                botao("Excluir", "perigo", ao_clicar=self.excluir, icone="lixeira"),
            )
        )
        split.addWidget(esq)

        self.painel = Cartao()
        self.painel.setMinimumWidth(360)
        self.d_nome = rotulo("Selecione um cliente", "secao")
        self.d_info = rotulo("", "suave")
        self.d_info.setTextFormat(Qt.RichText)
        self.d_info.setWordWrap(True)
        self.painel.lay.addWidget(self.d_nome)
        self.painel.lay.addWidget(self.d_info)
        self.painel.lay.addWidget(secao("Histórico de ordens de serviço", "os"))
        self.tab_os = Tabela(["Nº", "Equipamento", "Status", "Total"], esticar=1)
        self.tab_os.setItemDelegateForColumn(2, StatusDelegate(db.COR_STATUS, self.tab_os))
        self.tab_os.doubleClicked.connect(self._abrir_os)
        self.painel.lay.addWidget(self.tab_os, 1)
        split.addWidget(self.painel)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 2)
        lay.addWidget(split, 1)

    def atualizar(self, *_):
        sel = self.tabela.id_selecionado()
        dados = self.banco.listar_clientes(self.busca.text())
        self.tabela.preencher(
            [[c["nome"], c["telefone"], c["whatsapp"], c["cidade"], c["n_os"]] for c in dados],
            [c["id"] for c in dados],
            alinhar_direita=(4,),
        )
        if sel:
            self.tabela.selecionar_id(sel)
        elif dados:
            self.tabela.selectRow(0)
        self._detalhe()

    def _detalhe(self):
        cid = self.tabela.id_selecionado()
        if not cid:
            self.d_nome.setText("Selecione um cliente")
            self.d_info.setText("")
            self.tab_os.setRowCount(0)
            return
        c = self.banco.obter_cliente(cid)
        self.d_nome.setText(c["nome"])
        end = ", ".join(x for x in (c["endereco"], c["bairro"], c["cidade"]) if x)
        partes = [
            f"<b>Telefone:</b> {c['telefone'] or '—'} &nbsp;&nbsp; <b>WhatsApp:</b> {c['whatsapp'] or '—'}",
            f"<b>E-mail(s):</b> {c['email'] or '—'}",
            f"<b>CPF/CNPJ:</b> {c['documento'] or '—'} &nbsp;&nbsp; <b>IE:</b> {c['ie'] or '—'}",
            f"<b>Endereço:</b> {end or '—'}" + (f" — CEP {c['cep']}" if c["cep"] else ""),
        ]
        if c["observacoes"]:
            partes.append(f"<i>{c['observacoes']}</i>")
        self.d_info.setText("<br>".join(partes))
        oss = self.banco.listar_os(cliente_id=cid)
        self.tab_os.preencher(
            [[db.numero_os(o["id"]), o["equipamento"], o["status"], moeda(o["total"])] for o in oss],
            [o["id"] for o in oss],
            alinhar_direita=(3,),
        )

    def novo(self):
        d = ClienteDialog(self.banco, parent=self)
        if d.exec():
            self.atualizar()
            self.tabela.selecionar_id(d.cid)

    def editar(self, *_):
        cid = self.tabela.id_selecionado()
        if cid and ClienteDialog(self.banco, cid, self).exec():
            self.atualizar()

    def excluir(self):
        cid = self.tabela.id_selecionado()
        if not cid:
            return
        c = self.banco.obter_cliente(cid)
        if confirmar(self, "Excluir cliente", f"Excluir o cliente “{c['nome']}”?"):
            if not self.banco.excluir_cliente(cid):
                aviso(
                    self,
                    "Não é possível excluir",
                    "Este cliente possui ordens de serviço registradas e não pode ser excluído.",
                )
            self.atualizar()

    def _nova_os(self):
        cid = self.tabela.id_selecionado()
        if cid:
            self.janela.nova_os(cliente_id=cid)
            self.atualizar()

    def _abrir_os(self, *_):
        oid = self.tab_os.id_selecionado()
        if oid:
            self.janela.editar_os(oid)
            self.atualizar()
