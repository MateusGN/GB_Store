"""Tela inicial com resumo da loja."""

from datetime import datetime

from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from .. import db
from . import theme
from .widgets import (
    Cartao,
    CartaoResumo,
    StatusDelegate,
    Tabela,
    botao,
    cabecalho,
    data_br,
    linha,
    moeda,
    numero,
    secao,
)


def saudacao():
    h = datetime.now().hour
    return "Bom dia" if h < 12 else "Boa tarde" if h < 18 else "Boa noite"


class PaginaInicio(QWidget):
    def __init__(self, banco: db.Banco, janela):
        super().__init__()
        self.banco, self.janela = banco, janela
        lay = QVBoxLayout(self)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(16)
        self.cab = cabecalho(f"{saudacao()}!", "Aqui está um resumo da sua loja hoje.")
        lay.addLayout(
            linha(
                self.cab,
                None,
                botao("Nova OS", "primario", ao_clicar=lambda: janela.nova_os(), icone="os"),
                botao("Nova venda", ao_clicar=lambda: janela.nova_venda(), icone="venda"),
                botao("Novo produto", ao_clicar=lambda: janela.ir_para("produtos", "novo"), icone="produto"),
                botao("Novo cliente", ao_clicar=lambda: janela.ir_para("clientes", "novo"), icone="cliente_novo"),
            )
        )

        grade = QGridLayout()
        grade.setSpacing(14)
        self.c_os = CartaoResumo("os", "OS em andamento", theme.PRIMARIA)
        self.c_concl = CartaoResumo("ok", "Prontas para entregar", theme.SUCESSO)
        self.c_baixo = CartaoResumo("alerta", "Peças com estoque baixo", theme.ALERTA)
        self.c_prod = CartaoResumo("produto", "Produtos cadastrados", theme.ESCURO)
        self.c_comp = CartaoResumo("componente", "Componentes / peças", theme.ESCURO)
        self.c_cli = CartaoResumo("clientes", "Clientes", theme.ESCURO)
        self.c_os.clicado.connect(lambda: janela.ir_para("os"))
        self.c_concl.clicado.connect(lambda: janela.ir_para("os"))
        self.c_baixo.clicado.connect(lambda: janela.ir_para("componentes"))
        self.c_prod.clicado.connect(lambda: janela.ir_para("produtos"))
        self.c_comp.clicado.connect(lambda: janela.ir_para("componentes"))
        self.c_cli.clicado.connect(lambda: janela.ir_para("clientes"))
        for i, c in enumerate([self.c_os, self.c_concl, self.c_baixo, self.c_prod, self.c_comp, self.c_cli]):
            grade.addWidget(c, i // 3, i % 3)
        lay.addLayout(grade)

        baixo = QHBoxLayout()
        baixo.setSpacing(14)
        c1 = Cartao()
        c1.lay.addLayout(
            linha(
                secao("Últimas ordens de serviço", "os"),
                None,
                botao("Ver todas", ao_clicar=lambda: janela.ir_para("os")),
            )
        )
        self.t_os = Tabela(["Nº", "Cliente", "Equipamento", "Entrada", "Status", "Total"], esticar=2)
        self.t_os.setItemDelegateForColumn(4, StatusDelegate(db.COR_STATUS, self.t_os))
        self.t_os.doubleClicked.connect(lambda *_: self._abrir_os())
        c1.lay.addWidget(self.t_os)
        baixo.addWidget(c1, 3)
        c2 = Cartao()
        c2.lay.addWidget(secao("Estoque baixo", "alerta"))
        self.t_baixo = Tabela(["Peça", "Estoque", "Mínimo"], esticar=0)
        c2.lay.addWidget(self.t_baixo)
        baixo.addWidget(c2, 2)
        lay.addLayout(baixo, 1)

    def atualizar(self):
        self.cab.findChild(QLabel, "titulo").setText(f"{saudacao()}!")
        r = self.banco.resumo()
        self.c_os.definir(r["os_andamento"])
        self.c_concl.definir(r["os_concluidas"])
        self.c_baixo.definir(r["baixo"])
        self.c_prod.definir(r["produtos"])
        self.c_comp.definir(r["componentes"])
        self.c_cli.definir(r["clientes"])
        oss = self.banco.listar_os(limite=12)
        self.t_os.preencher(
            [
                [
                    db.numero_os(o["id"]),
                    o["cliente_nome"],
                    o["equipamento"],
                    data_br(o["data_entrada"]),
                    o["status"],
                    moeda(o["total"]),
                ]
                for o in oss
            ],
            [o["id"] for o in oss],
            alinhar_direita=(5,),
        )
        bx = self.banco.listar_componentes(so_baixo=True)
        self.t_baixo.preencher(
            [[c["nome"], f"{numero(c['quantidade'])} {c['unidade'] or ''}", numero(c["estoque_minimo"])] for c in bx],
            [c["id"] for c in bx],
            alinhar_direita=(1, 2),
            cores={(i, 1): theme.PERIGO for i in range(len(bx))},
        )

    def _abrir_os(self):
        oid = self.t_os.id_selecionado()
        if oid:
            self.janela.editar_os(oid)
