"""Telas da nota fiscal de serviço (NFS-e): configuração, emissão com prévia, consulta e cancelamento."""

from decimal import Decimal
from pathlib import Path

from PySide6.QtCore import QDate, Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .. import db, envio, nfse
from .envio_orcamento import _executar_com_espera, enviar_por_email, enviar_por_whatsapp
from .widgets import (
    Cartao,
    abrir_arquivo,
    aviso,
    botao,
    campo_data,
    campo_moeda,
    confirmar,
    data_br,
    info,
    linha,
    moeda,
    rotulo,
    secao,
)

COR_HOMOLOG = "#f59e0b"
COR_PROD = "#16a34a"


def _form():
    f = QFormLayout()
    f.setSpacing(9)
    f.setLabelAlignment(Qt.AlignRight)
    return f


def _dica(texto):
    r = rotulo(texto, "suave")
    r.setWordWrap(True)
    r.setTextFormat(Qt.RichText)
    r.setOpenExternalLinks(True)
    return r


def _combo(opcoes: dict, atual: str) -> QComboBox:
    c = QComboBox()
    for k, v in opcoes.items():
        c.addItem(f"{k} - {v}" if k.isdigit() else v, k)
    i = c.findData(atual)
    c.setCurrentIndex(max(i, 0))
    return c


def _mostrar_erro(parent, titulo, e: Exception):
    if isinstance(e, nfse.ErroNFSe):
        caixa = QMessageBox(parent)
        caixa.setIcon(QMessageBox.Warning)
        caixa.setWindowTitle(titulo)
        caixa.setText(str(e))
        if e.detalhes:
            caixa.setInformativeText("Resposta do Sistema Nacional:\n• " + "\n• ".join(e.detalhes))
        caixa.addButton("OK", QMessageBox.AcceptRole)
        caixa.exec()
    else:
        aviso(parent, titulo, f"Erro inesperado: {e}")


def _com_conexao_propria(banco: db.Banco, funcao, *args):
    """Roda funcao(banco, *args) numa thread com uma conexão própria ao banco: o SQLite não deixa usar numa
    thread a conexão criada em outra (a da tela)."""
    outro = db.Banco(banco.caminho)
    try:
        return funcao(outro, *args)
    finally:
        outro.con.close()


def configurado(cfg: dict) -> bool:
    if cfg.get("nfse_cert_origem") == "windows":
        tem_cert = bool(cfg.get("nfse_cert_thumb"))
    else:
        tem_cert = bool(cfg.get("nfse_pfx") and cfg.get("nfse_pfx_senha"))
    return bool(tem_cert and cfg.get("nfse_ctribnac") and cfg.get("nfse_cnpj"))


def resumo_config(cfg: dict) -> str:
    if not configurado(cfg):
        return (
            "Ainda não configurada. Escolha o certificado digital A1 (.pfx) da empresa e preencha os dados "
            "fiscais que o contador passar."
        )
    amb = (
        "HOMOLOGAÇÃO (notas de teste, sem valor fiscal)"
        if cfg.get("nfse_ambiente") != "producao"
        else "PRODUÇÃO (notas de verdade)"
    )
    return (
        f"Emitindo em {amb} para o CNPJ {nfse.formatar_doc(cfg.get('nfse_cnpj'))}. "
        f"Código de serviço {cfg.get('nfse_ctribnac')}. Certificado: "
        f"{'instalado no Windows' if cfg.get('nfse_cert_origem') == 'windows' else Path(cfg.get('nfse_pfx')).name}."
    )


# ================================================================== configuração
class ConfigNFSeDialog(QDialog):
    def __init__(self, banco: db.Banco, parent=None):
        super().__init__(parent)
        self.banco = banco
        nfse.preparar_banco(banco)
        cfg = banco.config()
        self.setWindowTitle("Nota fiscal de serviço (NFS-e)")
        self.resize(760, 760)
        externo = QVBoxLayout(self)
        externo.addWidget(rotulo("Nota fiscal de serviço eletrônica (NFS-e nacional)", "titulo"))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        corpo = QWidget()
        corpo.setObjectName("transparente")
        lay = QVBoxLayout(corpo)
        lay.setContentsMargins(0, 0, 6, 0)
        scroll.setWidget(corpo)
        externo.addWidget(scroll, 1)

        # ---------------------------------------------------------- certificado
        c = Cartao()
        c.lay.addWidget(secao("Certificado digital e ambiente", "config"))
        f = _form()
        self.ambiente = _combo(nfse.AMBIENTES, cfg.get("nfse_ambiente", "homologacao"))
        self.ambiente.currentIndexChanged.connect(self._cor_ambiente)
        self.origem = _combo(
            {"windows": "Instalado no Windows (o mesmo que o navegador usa)", "arquivo": "Arquivo .pfx / .p12"},
            cfg.get("nfse_cert_origem", "windows"),
        )
        self.origem.currentIndexChanged.connect(self._origem_mudou)
        self._thumb_salvo = cfg.get("nfse_cert_thumb", "")
        self._certs_win = []
        self.lista_cert = QComboBox()
        self.lista_cert.currentIndexChanged.connect(self._cert_win_escolhido)
        self.pfx = QLineEdit(cfg.get("nfse_pfx", ""))
        self.pfx.setPlaceholderText(r"C:\...\certificado.pfx")
        self._senha_salva = cfg.get("nfse_pfx_senha", "")
        self.senha = QLineEdit()
        self.senha.setEchoMode(QLineEdit.Password)
        self.senha.setPlaceholderText(
            "•••••• (senha salva, deixe em branco para manter)" if self._senha_salva else "Senha do certificado"
        )
        f.addRow("Ambiente", self.ambiente)
        f.addRow("Onde está o certificado", self.origem)
        b_lista = botao("Atualizar lista", ao_clicar=self._carregar_lista)
        b_lista.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self.lista_cert.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        f.addRow("Certificado", linha(self.lista_cert, b_lista))
        f.addRow("Arquivo do certificado (.pfx)", linha(self.pfx, botao("Escolher...", ao_clicar=self._escolher_pfx)))
        f.addRow("Senha do certificado", self.senha)
        self._form_cert = f
        c.lay.addLayout(f)
        self.lbl_cert = rotulo("", "suave")
        self.lbl_cert.setWordWrap(True)
        c.lay.addWidget(self.lbl_cert)
        c.lay.addWidget(
            _dica(
                "Use o certificado <b>e-CNPJ A1</b> da empresa. Se ele já está instalado no Windows (o navegador acha "
                "ele), escolha <b>Instalado no Windows</b> e selecione na lista: não precisa exportar nem de senha, e a "
                "chave continua guardada no Windows.<br>Se preferir o arquivo .pfx, a senha fica guardada protegida pelo "
                "Windows (só o seu usuário neste computador consegue ler). O certificado nunca sai deste computador.<br>"
                "<b>Comece em Homologação</b>: as notas de teste não têm valor fiscal. Depois que der tudo certo, "
                "troque para Produção."
            )
        )
        c.lay.addLayout(
            linha(
                None,
                botao("Verificar certificado", icone="ok", ao_clicar=self._verificar),
                botao("Testar conexão com o governo", icone="link", ao_clicar=self._testar),
            )
        )
        lay.addWidget(c)

        # ---------------------------------------------------------- dados fiscais
        c2 = Cartao()
        c2.lay.addWidget(secao("Dados fiscais da empresa (confirme com o contador)", "dinheiro"))
        f2 = _form()
        self.cnpj = QLineEdit(nfse.formatar_doc(cfg.get("nfse_cnpj", "")))
        self.im = QLineEdit(cfg.get("nfse_im", ""))
        self.im.setPlaceholderText("Inscrição municipal (o programa só envia se a prefeitura exigir)")
        self.municipio = QLineEdit(cfg.get("nfse_municipio", ""))
        self.municipio.setPlaceholderText("7 números (Magé = 3302502)")
        self.op_simples = _combo(nfse.OP_SIMPLES, cfg.get("nfse_op_simples", "3"))
        self.op_simples.currentIndexChanged.connect(self._habilitar)
        self.reg_ap = _combo(nfse.REG_AP_SN, cfg.get("nfse_reg_ap_sn", "1"))
        self.reg_esp = _combo(nfse.REG_ESPECIAL, cfg.get("nfse_reg_especial", "0"))
        self.ctribnac = QLineEdit(cfg.get("nfse_ctribnac", ""))
        self.ctribnac.setPlaceholderText("6 números, ex.: 14.01.01")
        self.ctribmun = QLineEdit(cfg.get("nfse_ctribmun", ""))
        self.ctribmun.setPlaceholderText("Opcional (3 números)")
        self.nbs = QLineEdit(cfg.get("nfse_nbs", ""))
        self.nbs.setPlaceholderText("Código NBS, 9 números (o contador informa)")
        self.aliquota = QLineEdit(cfg.get("nfse_aliquota", ""))
        self.aliquota.setPlaceholderText(
            "Ex.: 2,79 — obrigatória com ISS retido; o programa só envia quando a regra pede"
        )
        self.aprox = QLineEdit(cfg.get("nfse_trib_aprox_sn", ""))
        self.aprox.setPlaceholderText("Obrigatório no Simples (ME/EPP). Ex.: 6,00")
        self.serie = QLineEdit(cfg.get("nfse_serie", "1"))
        self.valor = _combo(
            {
                "total": "Valor total da OS (peças + serviços)",
                "servicos": "Só mão de obra e serviços (sem as peças do estoque)",
            },
            cfg.get("nfse_valor", "total"),
        )
        f2.addRow("CNPJ", self.cnpj)
        f2.addRow("Inscrição municipal", self.im)
        f2.addRow("Município (código IBGE)", self.municipio)
        f2.addRow("Situação no Simples Nacional", self.op_simples)
        f2.addRow("Regime de apuração (Simples)", self.reg_ap)
        f2.addRow("Regime especial de tributação", self.reg_esp)
        f2.addRow("Código de tributação nacional", self.ctribnac)
        f2.addRow("Código de tributação municipal", self.ctribmun)
        f2.addRow("Código NBS", self.nbs)
        f2.addRow("Alíquota do ISS (%)", self.aliquota)
        f2.addRow("Tributos aproximados (%)", self.aprox)
        f2.addRow("Valor da nota", self.valor)
        f2.addRow("Série da DPS", self.serie)
        c2.lay.addLayout(f2)
        c2.lay.addWidget(
            _dica(
                "<b>Pergunte ao contador:</b> situação no Simples e regime de apuração; o <b>código de tributação "
                "nacional</b> do serviço (para conserto/manutenção de motores e bombas costuma ser do item 14.01 "
                "da lista da LC 116, e para recondicionamento/rebobinamento de motores o item 14.03); o código NBS; "
                "a alíquota de ISS (no Simples ME/EPP é a alíquota efetiva da faixa); e se a nota deve ter o valor "
                "total da OS ou só os serviços (as peças podem ser tributadas pelo ICMS)."
            )
        )
        lay.addWidget(c2)
        lay.addStretch()

        externo.addLayout(
            linha(
                None,
                botao("Cancelar", ao_clicar=self.reject),
                botao("Salvar", "primario", icone="salvar", ao_clicar=self._salvar),
            )
        )
        self._habilitar()
        self._cor_ambiente()
        self._origem_mudou()
        if self._windows():
            QTimer.singleShot(0, self._carregar_lista)
        else:
            self._mostrar_cert_salvo()

    # ------------------------------------------------------------- certificado do Windows
    def _windows(self) -> bool:
        return self.origem.currentData() == "windows"

    def _origem_mudou(self, *_):
        w = self._windows()
        f = self._form_cert
        f.setRowVisible(2, w)
        f.setRowVisible(3, not w)
        f.setRowVisible(4, not w)
        self.lbl_cert.setText("")
        if w and not self._certs_win and self.isVisible():
            self._carregar_lista()

    def _carregar_lista(self, *_):
        res = {}
        erro = _executar_com_espera(
            self,
            "Lendo os certificados instalados no Windows...",
            lambda: res.setdefault("l", nfse.certificados_windows()),
        )
        if erro:
            self.lbl_cert.setText(f"⚠ {erro}")
            return
        self._certs_win = res["l"]
        atual = self.lista_cert.currentData() or self._thumb_salvo
        cnpj = nfse.so_digitos(self.cnpj.text()) if hasattr(self, "cnpj") else ""
        self.lista_cert.blockSignals(True)
        self.lista_cert.clear()
        for cert in self._certs_win:
            extra = f" · CNPJ {nfse.formatar_doc(cert.cnpj)}" if cert.cnpj else ""
            venc = " · VENCIDO" if cert.vencido else f" · até {cert.validade:%d/%m/%Y}"
            self.lista_cert.addItem(f"{cert.titular}{extra}{venc}", cert.thumb)
        i = self.lista_cert.findData(atual)
        if i < 0 and cnpj:
            i = next((n for n, c in enumerate(self._certs_win) if c.cnpj[:8] == cnpj[:8] and not c.vencido), -1)
        self.lista_cert.setCurrentIndex(max(i, 0))
        self.lista_cert.blockSignals(False)
        if not self._certs_win:
            self.lbl_cert.setText("⚠ Nenhum certificado com chave privada encontrado no Windows deste usuário.")
        else:
            self._cert_win_escolhido()

    def _cert_win_escolhido(self, *_):
        thumb = self.lista_cert.currentData()
        cert = next((c for c in self._certs_win if c.thumb == thumb), None)
        if cert:
            self._mostrar_cert(cert)

    def _habilitar(self, *_):
        self.reg_ap.setEnabled(self.op_simples.currentData() == "3")

    def _cor_ambiente(self, *_):
        cor = COR_PROD if self.ambiente.currentData() == "producao" else COR_HOMOLOG
        self.ambiente.setStyleSheet(f"QComboBox {{ border: 2px solid {cor}; }}")

    def _escolher_pfx(self):
        inicio = str(Path(self.pfx.text()).parent) if self.pfx.text() else str(Path.home())
        arq, _ = QFileDialog.getOpenFileName(
            self, "Escolher certificado A1", inicio, "Certificado digital (*.pfx *.p12)"
        )
        if arq:
            self.pfx.setText(str(Path(arq)))
            self.lbl_cert.setText('Clique em "Verificar certificado" para conferir a senha.')

    def _senha_atual(self) -> str:
        if self.senha.text():
            return self.senha.text()
        return envio.ler_senha(self._senha_salva) if self._senha_salva else ""

    def _mostrar_cert_salvo(self):
        if self.pfx.text() and self._senha_salva:
            try:
                self._mostrar_cert(nfse.carregar_certificado(self.pfx.text(), self._senha_atual()))
            except Exception as e:  # noqa: BLE001
                self.lbl_cert.setText(f"⚠ {e}")

    def _mostrar_cert(self, cert):
        venc = " — VENCIDO!" if cert.vencido else ""
        self.lbl_cert.setText(
            f"✔ {cert.titular} · CNPJ {nfse.formatar_doc(cert.cnpj) or '—'} · válido até {cert.validade:%d/%m/%Y}{venc}"
        )

    def _verificar(self) -> bool:
        try:
            if self._windows():
                if not self.lista_cert.currentData():
                    raise nfse.ErroNFSe("Escolha o certificado na lista (clique em Atualizar lista).")
                cert = nfse.certificado_windows(self.lista_cert.currentData())
            else:
                cert = nfse.carregar_certificado(self.pfx.text().strip(), self._senha_atual())
        except Exception as e:  # noqa: BLE001
            _mostrar_erro(self, "Certificado", e)
            return False
        self._mostrar_cert(cert)
        if cert.cnpj and not nfse.so_digitos(self.cnpj.text()):
            self.cnpj.setText(nfse.formatar_doc(cert.cnpj))
        return True

    def _dados(self) -> dict:
        return dict(
            nfse_ambiente=self.ambiente.currentData(),
            nfse_pfx=self.pfx.text().strip(),
            nfse_cert_origem=self.origem.currentData(),
            nfse_cert_thumb=(self.lista_cert.currentData() or "") if self._windows() else self._thumb_salvo,
            nfse_cnpj=nfse.so_digitos(self.cnpj.text()),
            nfse_im=self.im.text().strip(),
            nfse_municipio=nfse.so_digitos(self.municipio.text()),
            nfse_op_simples=self.op_simples.currentData(),
            nfse_reg_ap_sn=self.reg_ap.currentData(),
            nfse_reg_especial=self.reg_esp.currentData(),
            nfse_ctribnac=nfse.so_digitos(self.ctribnac.text()),
            nfse_ctribmun=nfse.so_digitos(self.ctribmun.text()),
            nfse_nbs=nfse.so_digitos(self.nbs.text()),
            nfse_aliquota=self.aliquota.text().strip(),
            nfse_trib_aprox_sn=self.aprox.text().strip(),
            nfse_valor=self.valor.currentData(),
            nfse_serie=nfse.so_digitos(self.serie.text()) or "1",
        )

    def _testar(self):
        if not self._verificar():
            return
        cfg = self.banco.config()
        cfg.update(self._dados())
        resultado = {}
        try:
            if not self._windows():
                cfg["nfse_pfx_senha"] = (
                    envio.proteger_senha(self._senha_atual(), "nfse") if self.senha.text() else self._senha_salva
                )
        except OSError as e:
            aviso(self, "Senha", str(e))
            return
        erro = _executar_com_espera(
            self,
            "Conectando ao Sistema Nacional da NFS-e...",
            lambda: resultado.setdefault("txt", nfse.testar_conexao(cfg)),
        )
        if erro:
            _mostrar_erro(self, "Teste de conexão", erro)
        else:
            info(self, "Teste de conexão", resultado["txt"])

    def _salvar(self):
        d = self._dados()
        erros = []
        if d["nfse_cnpj"] and not nfse.cnpj_valido(d["nfse_cnpj"]):
            erros.append("CNPJ inválido.")
        if d["nfse_municipio"] and len(d["nfse_municipio"]) != 7:
            erros.append("Código IBGE do município deve ter 7 números.")
        if d["nfse_ctribnac"] and len(d["nfse_ctribnac"]) != 6:
            erros.append("Código de tributação nacional deve ter 6 números (ex.: 14.01.01).")
        if d["nfse_nbs"] and len(d["nfse_nbs"]) != 9:
            erros.append("Código NBS deve ter 9 números.")
        if erros:
            aviso(self, "Configuração da NFS-e", "\n".join(erros))
            return
        if self._windows() and not d["nfse_cert_thumb"]:
            aviso(self, "Certificado", "Escolha o certificado na lista.")
            return
        if self.senha.text() and not self._windows():
            if not self._verificar():
                return
            try:
                d["nfse_pfx_senha"] = envio.proteger_senha(self.senha.text(), "nfse")
            except OSError as e:
                aviso(self, "Senha", str(e))
                return
        antes = self.banco.config().get("nfse_ambiente")
        if (
            d["nfse_ambiente"] == "producao"
            and antes != "producao"
            and not confirmar(
                self,
                "Produção",
                "Em PRODUÇÃO as notas emitidas valem de verdade (geram imposto).\n\n"
                "Já testou em homologação e o contador conferiu os dados?",
            )
        ):
            return
        self.banco.salvar_config(d)
        self.accept()


# ================================================================== emissão
class EmitirNFSeDialog(QDialog):
    def __init__(self, banco: db.Banco, oid, parent=None):
        super().__init__(parent)
        self.banco, self.oid = banco, oid
        self.nota = None
        cfg = banco.config()
        self.cfg = cfg
        d = nfse.dados_iniciais(banco, oid)
        os_ = banco.obter_os(oid)
        self._cli = banco.obter_cliente(os_["cliente_id"]) if os_["cliente_id"] else None
        self.setWindowTitle(f"Emitir NFS-e - OS {db.numero_os(oid)}")
        self.resize(780, 820)
        externo = QVBoxLayout(self)
        prod = cfg.get("nfse_ambiente") == "producao"
        faixa = rotulo(
            "PRODUÇÃO: esta nota vale de verdade" if prod else "HOMOLOGAÇÃO: nota de teste, sem valor fiscal"
        )
        faixa.setAlignment(Qt.AlignCenter)
        faixa.setStyleSheet(
            f"background:{COR_PROD if prod else COR_HOMOLOG}; color:white; font-weight:600; "
            "padding:6px; border-radius:8px;"
        )
        externo.addWidget(rotulo(f"Nota fiscal de serviço da OS {db.numero_os(oid)}", "titulo"))
        externo.addWidget(faixa)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        corpo = QWidget()
        corpo.setObjectName("transparente")
        lay = QVBoxLayout(corpo)
        lay.setContentsMargins(0, 0, 6, 0)
        scroll.setWidget(corpo)
        externo.addWidget(scroll, 1)

        # ---------------------------------------------------------- tomador
        t = d.tomador
        c = Cartao()
        c.lay.addWidget(secao("Cliente (tomador do serviço)", "cliente_novo"))
        g = QGridLayout()
        g.setHorizontalSpacing(10)
        g.setVerticalSpacing(6)
        self.nome = QLineEdit(t.nome)
        self.doc = QLineEdit(nfse.formatar_doc(t.documento))
        self.doc.setPlaceholderText("CPF ou CNPJ (vazio = consumidor não identificado)")
        self.email = QLineEdit(t.email)
        self.fone = QLineEdit(t.telefone)
        self.com_end = QCheckBox("Informar o endereço do cliente na nota")
        self.com_end.setChecked(t.informar_endereco)
        self.com_end.toggled.connect(self._habilitar_end)
        self.cep = QLineEdit(t.cep)
        self.cep.setPlaceholderText("00000-000")
        self.cep.editingFinished.connect(self._cep_auto)
        self.mun = QLineEdit(t.municipio)
        self.mun.setPlaceholderText("código IBGE")
        self.lbl_mun = rotulo("", "suave")
        self.lgr = QLineEdit(t.logradouro)
        self.nro = QLineEdit(t.numero)
        self.nro.setMaximumWidth(90)
        self.cpl = QLineEdit(t.complemento)
        self.bairro = QLineEdit(t.bairro)
        campos = [
            ("Nome / Razão social", self.nome, 0, 0, 3),
            ("CPF / CNPJ", self.doc, 1, 0, 1),
            ("E-mail", self.email, 1, 2, 1),
            ("Telefone", self.fone, 2, 0, 1),
        ]
        for txt, w, r, col, span in campos:
            g.addWidget(rotulo(txt, "suave"), r, col)
            g.addWidget(w, r, col + 1, 1, span)
        lay_end = QGridLayout()
        lay_end.setHorizontalSpacing(10)
        lay_end.setVerticalSpacing(6)
        lay_end.addWidget(rotulo("CEP", "suave"), 0, 0)
        lay_end.addLayout(linha(self.cep, botao("Buscar CEP", icone="busca", ao_clicar=self._buscar_cep)), 0, 1)
        lay_end.addWidget(rotulo("Município", "suave"), 0, 2)
        lay_end.addLayout(linha(self.mun, self.lbl_mun), 0, 3)
        lay_end.addWidget(rotulo("Rua", "suave"), 1, 0)
        lay_end.addWidget(self.lgr, 1, 1)
        lay_end.addWidget(rotulo("Número", "suave"), 1, 2)
        lay_end.addWidget(self.nro, 1, 3)
        lay_end.addWidget(rotulo("Complemento", "suave"), 2, 0)
        lay_end.addWidget(self.cpl, 2, 1)
        lay_end.addWidget(rotulo("Bairro", "suave"), 2, 2)
        lay_end.addWidget(self.bairro, 2, 3)
        self._widgets_end = [self.cep, self.mun, self.lgr, self.nro, self.cpl, self.bairro]
        c.lay.addLayout(g)
        c.lay.addWidget(self.com_end)
        c.lay.addLayout(lay_end)
        self.salvar_cliente = QCheckBox("Guardar CPF/CNPJ e endereço no cadastro do cliente")
        self.salvar_cliente.setChecked(True)
        self.salvar_cliente.setVisible(bool(self._cli))
        c.lay.addWidget(self.salvar_cliente)
        lay.addWidget(c)

        # ---------------------------------------------------------- serviço
        c2 = Cartao()
        c2.lay.addWidget(secao("Serviço", "ferramenta"))
        f = _form()
        self.descricao = QPlainTextEdit(d.descricao)
        self.descricao.setMinimumHeight(120)
        self.valor = campo_moeda()
        self.valor.setValue(float(d.valor))
        self.competencia = campo_data()
        self.competencia.setDate(QDate.fromString(d.competencia, "yyyy-MM-dd"))
        self.retido = QCheckBox("ISS retido pelo cliente (só para empresa que retém o ISS)")
        self.info_compl = QLineEdit(d.info_complementar)
        total_os = os_["total"] or 0
        f.addRow("Descrição do serviço", self.descricao)
        f.addRow(
            "Valor do serviço", linha(self.valor, rotulo(f"Total da OS: {moeda(total_os)}", "suave"), esticar_fim=True)
        )
        f.addRow("Competência (data do serviço)", self.competencia)
        f.addRow("", self.retido)
        f.addRow("Informações complementares", self.info_compl)
        c2.lay.addLayout(f)
        cod = cfg.get("nfse_ctribnac", "")
        c2.lay.addWidget(
            _dica(
                f"Código de serviço: <b>{cod[:2]}.{cod[2:4]}.{cod[4:]}</b> · "
                f"{nfse.OP_SIMPLES.get(cfg.get('nfse_op_simples'), '')} · "
                f"ISS: {('alíquota ' + cfg['nfse_aliquota'] + '%') if cfg.get('nfse_aliquota') else 'alíquota da prefeitura'}"
                " (para mudar: Configurações &gt; Nota fiscal)."
            )
        )
        lay.addWidget(c2)
        lay.addStretch()

        externo.addLayout(
            linha(
                None,
                botao("Cancelar", ao_clicar=self.reject),
                botao("Emitir NFS-e", "sucesso", icone="ok", ao_clicar=self._emitir),
            )
        )
        self._habilitar_end()

    def _habilitar_end(self, *_):
        for w in self._widgets_end:
            w.setEnabled(self.com_end.isChecked())

    def _cep_auto(self):
        if self.com_end.isChecked() and len(nfse.so_digitos(self.cep.text())) == 8 and not self.mun.text().strip():
            self._buscar_cep(silencioso=True)

    def _buscar_cep(self, *_, silencioso=False):
        res = {}
        erro = _executar_com_espera(
            self, "Consultando o CEP...", lambda: res.setdefault("d", nfse.consultar_cep(self.cep.text()))
        )
        if erro:
            if not silencioso:
                _mostrar_erro(self, "CEP", erro)
            return
        dd = res["d"]
        self.com_end.setChecked(True)
        self.cep.setText(nfse.so_digitos(dd.get("cep")))
        self.mun.setText(dd.get("ibge", ""))
        self.lbl_mun.setText(f"{dd.get('localidade', '')}/{dd.get('uf', '')}")
        if dd.get("logradouro") and not self.lgr.text().strip():
            self.lgr.setText(dd["logradouro"])
        if dd.get("bairro") and not self.bairro.text().strip():
            self.bairro.setText(dd["bairro"])

    def _dados(self) -> nfse.DadosNota:
        t = nfse.Tomador(
            nome=self.nome.text().strip(),
            documento=nfse.so_digitos(self.doc.text()),
            email=self.email.text().strip(),
            telefone=nfse.so_digitos(self.fone.text()),
            cep=nfse.so_digitos(self.cep.text()),
            municipio=nfse.so_digitos(self.mun.text()),
            logradouro=self.lgr.text().strip(),
            numero=self.nro.text().strip(),
            complemento=self.cpl.text().strip(),
            bairro=self.bairro.text().strip(),
            informar_endereco=self.com_end.isChecked(),
        )
        return nfse.DadosNota(
            os_id=self.oid,
            valor=Decimal(f"{self.valor.value():.2f}"),
            descricao=self.descricao.toPlainText().strip(),
            tomador=t,
            competencia=self.competencia.date().toString("yyyy-MM-dd"),
            iss_retido=self.retido.isChecked(),
            info_complementar=self.info_compl.text().strip(),
        )

    def _guardar_cliente(self, d: nfse.DadosNota):
        if not (self._cli and self.salvar_cliente.isChecked()):
            return
        t = d.tomador
        novos = {"documento": nfse.formatar_doc(t.documento), "cep": t.cep, "bairro": t.bairro}
        if t.informar_endereco and t.logradouro:
            novos["endereco"] = ", ".join(x for x in (t.logradouro, t.numero) if x) + (
                f" - {t.complemento}" if t.complemento else ""
            )
        atual = self.banco.obter_cliente(self._cli["id"])
        mudar = {k: v for k, v in novos.items() if v and not (atual[k] or "").strip()}
        if mudar:
            sets = ", ".join(f"{k}=?" for k in mudar)
            self.banco.con.execute(f"UPDATE clientes SET {sets} WHERE id=?", (*mudar.values(), self._cli["id"]))
            self.banco.con.commit()

    def _emitir(self):
        d = self._dados()
        problemas = nfse.validar(self.cfg, d)
        if problemas:
            aviso(self, "Confira os dados", "• " + "\n• ".join(problemas))
            return
        prod = self.cfg.get("nfse_ambiente") == "producao"
        quem = d.tomador.nome or "consumidor não identificado"
        texto = f"Emitir a nota fiscal de {moeda(float(d.valor))} para {quem}?\n\n" + (
            "Ambiente de PRODUÇÃO: a nota vale de verdade e gera imposto."
            if prod
            else "Ambiente de homologação: nota de teste, sem valor fiscal."
        )
        if not confirmar(self, "Emitir NFS-e", texto):
            return
        self._guardar_cliente(d)
        res = {}
        erro = _executar_com_espera(
            self,
            "Assinando e enviando a nota ao Sistema Nacional da NFS-e...",
            lambda: res.setdefault("nota", _com_conexao_propria(self.banco, nfse.emitir, d)),
        )
        if erro:
            _mostrar_erro(self, "NFS-e não emitida", erro)
            return
        self.nota = res["nota"]
        self.accept()


# ================================================================== nota emitida
class NotaDialog(QDialog):
    """Nota já emitida: abrir PDF, enviar ao cliente, cancelar."""

    def __init__(self, banco: db.Banco, nota, parent=None, recem_emitida=False):
        super().__init__(parent)
        self.banco, self.nota = banco, nota
        self.setWindowTitle(f"NFS-e nº {nota['numero']}")
        self.resize(620, 420)
        lay = QVBoxLayout(self)
        if recem_emitida:
            ok = rotulo("✔ Nota fiscal emitida com sucesso!")
            ok.setStyleSheet(f"color:{COR_PROD}; font-weight:600; font-size:15px;")
            lay.addWidget(ok)
        lay.addWidget(rotulo(f"NFS-e nº {nota['numero']}", "titulo"))
        c = Cartao()
        f = _form()
        situacao = nota["situacao"]
        if nota["ambiente"] == "homologacao":
            situacao += " (homologação, sem valor fiscal)"
        f.addRow("Situação", rotulo(situacao))
        f.addRow("Cliente", rotulo(nota["tomador"] or "—"))
        f.addRow("Valor", rotulo(moeda(nota["valor"])))
        f.addRow("Emitida em", rotulo(data_br(nota["emitida_em"]) + " " + (nota["emitida_em"] or "")[11:16]))
        ch = QLineEdit(nota["chave"] or "")
        ch.setReadOnly(True)
        f.addRow("Chave de acesso", ch)
        if nota["situacao"] == nfse.CANCELADA:
            f.addRow("Cancelada em", rotulo(data_br(nota["cancelada_em"])))
            m = rotulo(nota["motivo_cancelamento"] or "")
            m.setWordWrap(True)
            f.addRow("Motivo", m)
        c.lay.addLayout(f)
        lay.addWidget(c)
        lay.addStretch()
        ativa = nota["situacao"] == nfse.AUTORIZADA
        tem_os = bool(nota["os_id"] and banco.obter_os(nota["os_id"]))
        self.b_email = botao("E-mail", icone="email", ao_clicar=self._email)
        self.b_whats = botao("WhatsApp", icone="whatsapp", ao_clicar=self._whats)
        for b in (self.b_email, self.b_whats):
            b.setEnabled(ativa and tem_os)
        lay.addLayout(
            linha(
                botao("Abrir PDF", "sucesso", icone="pdf", ao_clicar=self._pdf),
                botao("Pasta", icone="pasta", ao_clicar=lambda: abrir_arquivo(nfse.pasta_notas())),
                self.b_email,
                self.b_whats,
                None,
                *([botao("Cancelar nota", "perigo", icone="lixeira", ao_clicar=self._cancelar)] if ativa else []),
                botao("Fechar", ao_clicar=self.accept),
            )
        )

    def _arquivo(self):
        try:
            return nfse.caminho_pdf(self.banco, self.nota)
        except Exception as e:  # noqa: BLE001
            _mostrar_erro(self, "PDF da nota", e)
            return None

    def _pdf(self):
        p = self._arquivo()
        if p:
            abrir_arquivo(p)

    def _email(self):
        p = self._arquivo()
        if p:
            enviar_por_email(self.banco, self.nota["os_id"], self, nota=(self.nota, p))

    def _whats(self):
        p = self._arquivo()
        if p:
            enviar_por_whatsapp(self.banco, self.nota["os_id"], self, nota=(self.nota, p))

    def _cancelar(self):
        d = CancelarDialog(self.banco, self.nota, self)
        if d.exec():
            self.nota = d.nota
            info(self, "Nota cancelada", f"A NFS-e nº {self.nota['numero']} foi cancelada.")
            self.accept()


class CancelarDialog(QDialog):
    def __init__(self, banco: db.Banco, nota, parent=None):
        super().__init__(parent)
        self.banco, self.nota = banco, nota
        self.setWindowTitle("Cancelar NFS-e")
        self.resize(520, 300)
        lay = QVBoxLayout(self)
        lay.addWidget(rotulo(f"Cancelar a NFS-e nº {nota['numero']} ({moeda(nota['valor'])})", "titulo"))
        c = Cartao()
        f = _form()
        self.codigo = _combo(nfse.MOTIVOS_CANCELAMENTO, "1")
        self.motivo = QPlainTextEdit()
        self.motivo.setPlaceholderText("Explique o motivo (mínimo 15 letras)")
        self.motivo.setFixedHeight(80)
        f.addRow("Motivo", self.codigo)
        f.addRow("Explicação", self.motivo)
        c.lay.addLayout(f)
        c.lay.addWidget(
            _dica(
                "O prazo para cancelar pelo sistema nacional depende da prefeitura; se passar do "
                "prazo, o cancelamento precisa ser pedido à prefeitura."
            )
        )
        lay.addWidget(c)
        lay.addStretch()
        lay.addLayout(
            linha(
                None,
                botao("Voltar", ao_clicar=self.reject),
                botao("Cancelar a nota", "perigo", icone="lixeira", ao_clicar=self._cancelar),
            )
        )

    def _cancelar(self):
        motivo = self.motivo.toPlainText().strip()
        if len(motivo) < 15:
            aviso(self, "Motivo", "Escreva o motivo com pelo menos 15 letras.")
            return
        if not confirmar(self, "Cancelar NFS-e", "Tem certeza? O cancelamento não pode ser desfeito."):
            return
        res = {}
        erro = _executar_com_espera(
            self,
            "Enviando o cancelamento...",
            lambda: res.setdefault(
                "nota",
                _com_conexao_propria(self.banco, nfse.cancelar, self.nota["id"], self.codigo.currentData(), motivo),
            ),
        )
        if erro:
            _mostrar_erro(self, "Cancelamento não aceito", erro)
            return
        self.nota = res["nota"]
        self.accept()


# ================================================================== entrada pela OS
def abrir_nfse_da_os(banco: db.Banco, oid, parent) -> bool:
    """Botão "Nota fiscal" da OS: mostra a nota autorizada ou abre a emissão. Devolve True se algo mudou."""
    nfse.preparar_banco(banco)
    ativa = nfse.nota_ativa(banco, oid)
    if ativa:
        NotaDialog(banco, ativa, parent).exec()
        return True
    cfg = banco.config()
    if not configurado(cfg):
        if not confirmar(
            parent,
            "Nota fiscal não configurada",
            "Para emitir NFS-e é preciso configurar o certificado digital e os dados fiscais "
            "(uma vez só).\n\nDeseja configurar agora?",
        ):
            return False
        if not ConfigNFSeDialog(banco, parent).exec() or not configurado(banco.config()):
            return False
        cfg = banco.config()
    os_ = banco.obter_os(oid)
    if os_["status"] not in ("Concluída", "Entregue") and not confirmar(
        parent,
        "OS não concluída",
        f'Esta OS está como "{os_["status"]}".\n\n'
        "A nota fiscal normalmente é emitida depois do serviço concluído. "
        "Emitir mesmo assim?",
    ):
        return False
    amb = cfg.get("nfse_ambiente", "homologacao")
    canceladas = [n for n in nfse.notas_da_os(banco, oid) if n["situacao"] == nfse.CANCELADA and n["ambiente"] == amb]
    if canceladas and not confirmar(
        parent,
        "Nota cancelada",
        f"Esta OS já teve a NFS-e nº {canceladas[0]['numero']}, que foi cancelada.\n\nEmitir uma nova nota?",
    ):
        return False
    d = EmitirNFSeDialog(banco, oid, parent)
    if d.exec() and d.nota:
        NotaDialog(banco, d.nota, parent, recem_emitida=True).exec()
        return True
    return False
