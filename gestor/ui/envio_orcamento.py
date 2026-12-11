"""Janelas para enviar o orçamento da OS por e-mail e por WhatsApp, e a configuração do envio."""

import threading
from pathlib import Path

from PySide6.QtCore import QMimeData, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QLineEdit,
    QPlainTextEdit,
    QProgressDialog,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .. import db, envio
from ..pdf_orcamento import gerar_pdf_os
from .widgets import Cartao, abrir_arquivo, aviso, botao, confirmar, info, linha, rotulo

LINK_SENHA_APP = "https://myaccount.google.com/apppasswords"


# ---------------------------------------------------------------- utilidades
def gerar_pdf(banco: db.Banco, oid, parent) -> Path | None:
    """Gera o PDF do orçamento mostrando um aviso amigável se der erro."""
    try:
        return gerar_pdf_os(banco, oid)
    except PermissionError:
        aviso(
            parent,
            "Não foi possível salvar",
            "O PDF parece estar aberto em outro programa. Feche o arquivo e tente novamente.",
        )
    except Exception as e:  # noqa: BLE001
        aviso(parent, "Erro ao gerar PDF", str(e))
    return None


def copiar_arquivo(caminho: Path):
    """Coloca o arquivo na área de transferência (como no Explorer: Ctrl+V cola o arquivo)."""
    dados = QMimeData()
    dados.setUrls([QUrl.fromLocalFile(str(caminho))])
    QGuiApplication.clipboard().setMimeData(dados)


def _executar_com_espera(parent, texto, funcao):
    """Roda funcao() numa thread mostrando uma janelinha de espera. Devolve a exceção (ou None)."""
    resultado = {}

    def alvo():
        try:
            funcao()
        except Exception as e:  # noqa: BLE001
            resultado["erro"] = e

    espera = QProgressDialog(texto, None, 0, 0, parent)
    espera.setWindowTitle("Aguarde")
    espera.setWindowModality(Qt.WindowModal)
    espera.setMinimumDuration(0)
    espera.show()
    t = threading.Thread(target=alvo, daemon=True)
    t.start()
    while t.is_alive():
        QApplication.processEvents()
        t.join(0.05)
    espera.close()
    return resultado.get("erro")


def _form():
    f = QFormLayout()
    f.setSpacing(10)
    f.setLabelAlignment(Qt.AlignRight)
    return f


# ======================================================== configuração do envio
class ConfigEnvioDialog(QDialog):
    def __init__(self, banco: db.Banco, parent=None):
        super().__init__(parent)
        self.banco = banco
        self.setWindowTitle("Envio de orçamentos")
        self.resize(680, 640)
        cfg = banco.config()
        lay = QVBoxLayout(self)
        lay.addWidget(rotulo("Envio de orçamentos por e-mail e WhatsApp", "titulo"))
        abas = QTabWidget()
        lay.addWidget(abas, 1)

        # ---------------------------------------------------------- conta de e-mail
        pag = QWidget()
        pag.setObjectName("transparente")
        lp = QVBoxLayout(pag)
        c = Cartao()
        f = _form()
        self.provedor = QComboBox()
        self.provedor.addItems(list(envio.PROVEDORES) + ["Outro"])
        self.provedor.activated.connect(self._provedor)
        self.servidor = QLineEdit(cfg.get("smtp_servidor", ""))
        self.servidor.setPlaceholderText("smtp.gmail.com")
        self.porta = QSpinBox()
        self.porta.setRange(1, 65535)
        self.porta.setValue(int(cfg.get("smtp_porta") or 587))
        self.usuario = QLineEdit(cfg.get("smtp_usuario", ""))
        self.usuario.setPlaceholderText("seuemail@gmail.com")
        self.nome = QLineEdit(cfg.get("smtp_nome", "") or cfg.get("loja_nome", ""))
        self.nome.setPlaceholderText("Nome que aparece para o cliente")
        self._senha_salva = cfg.get("smtp_senha", "")
        self.senha = QLineEdit()
        self.senha.setEchoMode(QLineEdit.Password)
        self.senha.setPlaceholderText(
            "•••••• (senha salva, deixe em branco para manter)" if self._senha_salva else "Senha de app (16 letras)"
        )
        self.copia = QCheckBox("Mandar uma cópia oculta para mim (fica registrado no meu e-mail)")
        self.copia.setChecked(cfg.get("email_copia", "1") == "1")
        f.addRow("Provedor", self.provedor)
        f.addRow("Servidor SMTP", self.servidor)
        f.addRow("Porta", self.porta)
        f.addRow("E-mail (login)", self.usuario)
        f.addRow("Nome do remetente", self.nome)
        f.addRow("Senha de app", self.senha)
        f.addRow("", self.copia)
        c.lay.addLayout(f)
        dica = rotulo(
            "<b>Gmail:</b> ative a verificação em duas etapas na conta Google e crie uma "
            f"<a href='{LINK_SENHA_APP}'>senha de app</a>; cole aqui as 16 letras (não use a senha normal).<br>"
            "<b>Outlook/Hotmail pessoal:</b> a Microsoft não aceita mais esse tipo de login em programas; "
            "prefira uma conta Gmail.<br>"
            "A senha fica guardada protegida pelo Windows (só o seu usuário neste computador consegue ler).",
            "suave",
        )
        dica.setTextFormat(Qt.RichText)
        dica.setOpenExternalLinks(True)
        dica.setWordWrap(True)
        c.lay.addWidget(dica)
        c.lay.addLayout(linha(None, botao("Enviar e-mail de teste para mim", icone="email", ao_clicar=self._testar)))
        lp.addWidget(c)
        lp.addStretch()
        abas.addTab(pag, "Conta de e-mail")

        # ---------------------------------------------------------- textos
        pag2 = QWidget()
        pag2.setObjectName("transparente")
        lt = QVBoxLayout(pag2)
        c2 = Cartao()
        f2 = _form()
        self.assunto = QLineEdit(cfg.get("email_assunto") or envio.ASSUNTO_PADRAO)
        self.modelo_email = QPlainTextEdit(cfg.get("email_modelo") or envio.EMAIL_PADRAO)
        self.modelo_email.setMinimumHeight(150)
        self.modelo_whats = QPlainTextEdit(cfg.get("whats_modelo") or envio.WHATS_PADRAO)
        self.modelo_whats.setMinimumHeight(150)
        f2.addRow("Assunto do e-mail", self.assunto)
        f2.addRow("Texto do e-mail", self.modelo_email)
        f2.addRow("Mensagem WhatsApp", self.modelo_whats)
        c2.lay.addLayout(f2)
        campos = rotulo(
            "Campos que são trocados automaticamente: "
            + envio.CAMPOS_TEXTO.replace(" ", "  ")
            + "<br>No WhatsApp, *texto* sai em negrito.",
            "suave",
        )
        campos.setTextFormat(Qt.RichText)
        campos.setWordWrap(True)
        c2.lay.addWidget(campos)
        c2.lay.addLayout(linha(None, botao("Voltar aos textos padrão", ao_clicar=self._textos_padrao)))
        lt.addWidget(c2)
        lt.addStretch()
        abas.addTab(pag2, "Textos das mensagens")

        lay.addLayout(
            linha(
                None,
                botao("Cancelar", ao_clicar=self.reject),
                botao("Salvar", "primario", icone="salvar", ao_clicar=self._salvar),
            )
        )
        self._sincronizar_provedor()

    def _sincronizar_provedor(self):
        atual = (self.servidor.text().strip().lower(), self.porta.value())
        for i, (srv, _porta) in enumerate(envio.PROVEDORES.values()):
            if atual[0] == srv:
                self.provedor.setCurrentIndex(i)
                return
        if not atual[0]:
            self.provedor.setCurrentIndex(0)
            self._provedor(0)
        else:
            self.provedor.setCurrentText("Outro")

    def _provedor(self, i):
        nome = self.provedor.itemText(i)
        if nome in envio.PROVEDORES:
            srv, porta = envio.PROVEDORES[nome]
            self.servidor.setText(srv)
            self.porta.setValue(porta)

    def _textos_padrao(self):
        self.assunto.setText(envio.ASSUNTO_PADRAO)
        self.modelo_email.setPlainText(envio.EMAIL_PADRAO)
        self.modelo_whats.setPlainText(envio.WHATS_PADRAO)

    def _senha_atual(self) -> str:
        if self.senha.text():
            return self.senha.text().replace(" ", "")  # senha de app do Google vem em blocos com espaços
        return envio.ler_senha(self._senha_salva)

    def _validar(self) -> bool:
        if not self.servidor.text().strip() or not envio.emails_validos(self.usuario.text()):
            aviso(self, "E-mail", "Informe o servidor SMTP e um e-mail de login válido.")
            return False
        return True

    def _testar(self):
        if not self._validar():
            return
        try:
            senha = self._senha_atual()
        except OSError as e:
            aviso(self, "Senha", str(e))
            return
        if not senha:
            aviso(self, "Senha", "Digite a senha de app.")
            return
        usuario = self.usuario.text().strip()
        resultado = {}
        erro = _executar_com_espera(
            self,
            "Enviando e-mail de teste...",
            lambda: resultado.setdefault(
                "porta",
                envio.enviar_email(
                    self.servidor.text().strip(),
                    self.porta.value(),
                    usuario,
                    senha,
                    [usuario],
                    "Teste - Gestor de Estoque",
                    "Se você recebeu este e-mail, o envio de orçamentos está funcionando.",
                    nome_remetente=self.nome.text().strip(),
                ),
            ),
        )
        if erro:
            aviso(self, "Falha no envio", envio.explicar_erro_email(erro))
            return
        extra = ""
        if resultado.get("porta") and resultado["porta"] != self.porta.value():
            extra = (
                f"\n\nA porta {self.porta.value()} não funcionou nesta rede, mas a {resultado['porta']} sim. "
                "Já troquei a porta na tela."
            )
            self.porta.setValue(resultado["porta"])
        info(self, "Tudo certo", f"E-mail de teste enviado para {usuario}.{extra}\nLembre de clicar em Salvar.")

    def _salvar(self):
        if (self.servidor.text().strip() or self.usuario.text().strip()) and not self._validar():
            return
        dados = dict(
            smtp_servidor=self.servidor.text().strip(),
            smtp_porta=str(self.porta.value()),
            smtp_usuario=self.usuario.text().strip(),
            smtp_nome=self.nome.text().strip(),
            email_copia="1" if self.copia.isChecked() else "0",
            email_assunto=self.assunto.text().strip(),
            email_modelo=self.modelo_email.toPlainText().strip(),
            whats_modelo=self.modelo_whats.toPlainText().strip(),
        )
        if self.senha.text():
            try:
                dados["smtp_senha"] = envio.proteger_senha(
                    self.senha.text().replace(" ", ""), self.usuario.text().strip()
                )
            except OSError as e:
                aviso(self, "Senha", str(e))
                return
        self.banco.salvar_config(dados)
        self.accept()


# ================================================================ e-mail
class EmailDialog(QDialog):
    def __init__(self, banco: db.Banco, oid, parent=None, nota=None):
        """nota=(linha da NFS-e, caminho do PDF) envia a nota fiscal em vez do orçamento."""
        super().__init__(parent)
        self.banco, self.oid, self.nota = banco, oid, nota
        self.setWindowTitle("Enviar nota fiscal por e-mail" if nota else "Enviar orçamento por e-mail")
        self.resize(640, 560)
        cfg = banco.config()
        os_ = banco.obter_os(oid)
        cli = banco.obter_cliente(os_["cliente_id"]) if os_["cliente_id"] else None
        if nota:
            from .. import nfse

            dados = nfse.dados_texto_nota(banco, nota[0])
            modelo_assunto, modelo_corpo = nfse.ASSUNTO_NFSE, nfse.EMAIL_NFSE
        else:
            dados = envio.dados_texto(banco, oid)
            modelo_assunto = cfg.get("email_assunto") or envio.ASSUNTO_PADRAO
            modelo_corpo = cfg.get("email_modelo") or envio.EMAIL_PADRAO
        lay = QVBoxLayout(self)
        lay.addWidget(
            rotulo(
                f"Enviar NFS-e nº {dados['numero']} por e-mail"
                if nota
                else f"Enviar orçamento {dados['orcamento']} por e-mail",
                "titulo",
            )
        )
        c = Cartao()
        f = _form()
        self.para = QLineEdit("; ".join(envio.emails_validos(cli["email"] if cli else "")))
        self.para.setPlaceholderText("email@cliente.com (vários: separe com ;)")
        self.assunto = QLineEdit(envio.preencher(modelo_assunto, dados))
        self.corpo = QPlainTextEdit(envio.preencher(modelo_corpo, dados))
        self.salvar_no_cliente = QCheckBox("Salvar este e-mail no cadastro do cliente")
        self._oferecer = bool(cli) and not (cli["email"] or "").strip()
        self.salvar_no_cliente.setVisible(self._oferecer)
        self.salvar_no_cliente.setChecked(True)
        self._cli = cli
        f.addRow("Para", self.para)
        f.addRow("", self.salvar_no_cliente)
        f.addRow("Assunto", self.assunto)
        f.addRow("Mensagem", self.corpo)
        c.lay.addLayout(f)
        conta = envio.config_email(cfg)
        anexo = f"PDF da nota fiscal ({nota[1].name})" if nota else "PDF do orçamento (gerado na hora)"
        c.lay.addWidget(rotulo(f"Anexo: {anexo}  ·  Enviado de: {conta['usuario']}", "suave"))
        lay.addWidget(c, 1)
        lay.addLayout(
            linha(
                botao("Configurar envio", icone="config", ao_clicar=self._configurar),
                None,
                botao("Cancelar", ao_clicar=self.reject),
                botao("Enviar", "primario", icone="email", ao_clicar=self._enviar),
            )
        )

    def _configurar(self):
        ConfigEnvioDialog(self.banco, self).exec()

    def _enviar(self):
        para = envio.emails_validos(self.para.text())
        if not para:
            aviso(self, "Destinatário", "Informe pelo menos um e-mail válido do cliente.")
            return
        cfg = self.banco.config()
        if not envio.email_configurado(cfg):
            aviso(self, "E-mail não configurado", "Configure a conta de e-mail de envio primeiro.")
            self._configurar()
            return
        conta = envio.config_email(cfg)
        try:
            senha = envio.ler_senha(conta["senha_protegida"])
        except OSError as e:
            aviso(self, "Senha", str(e))
            return
        pdf = self.nota[1] if self.nota else gerar_pdf(self.banco, self.oid, self)
        if not pdf:
            return
        resultado = {}
        erro = _executar_com_espera(
            self,
            "Enviando e-mail...",
            lambda: resultado.setdefault(
                "porta",
                envio.enviar_email(
                    conta["servidor"],
                    conta["porta"],
                    conta["usuario"],
                    senha,
                    para,
                    self.assunto.text().strip(),
                    self.corpo.toPlainText(),
                    [pdf],
                    nome_remetente=conta["nome"],
                    copia_para_mim=cfg.get("email_copia", "1") == "1",
                ),
            ),
        )
        if erro:
            aviso(self, "Falha no envio", envio.explicar_erro_email(erro))
            return
        if resultado.get("porta") and resultado["porta"] != conta["porta"]:
            self.banco.salvar_config({"smtp_porta": str(resultado["porta"])})
        if self._cli and self._oferecer and self.salvar_no_cliente.isChecked():
            self.banco.atualizar_contato_cliente(self._cli["id"], email="; ".join(para))
        oque = f"NFS-e nº {self.nota[0]['numero']}" if self.nota else "Orçamento"
        self.banco.registrar_envio_os(self.oid, f"{oque} enviado por e-mail para {', '.join(para)}")
        info(self, "E-mail enviado", f"{oque} enviado para:\n{', '.join(para)}")
        self.accept()


def enviar_por_email(banco: db.Banco, oid, parent, nota=None) -> bool:
    if not envio.email_configurado(banco.config()):
        if not confirmar(
            parent,
            "E-mail não configurado",
            "Para enviar e-mails é preciso configurar a conta de envio (uma vez só).\n\nDeseja configurar agora?",
        ):
            return False
        if not ConfigEnvioDialog(banco, parent).exec() or not envio.email_configurado(banco.config()):
            return False
    return bool(EmailDialog(banco, oid, parent, nota=nota).exec())


# ================================================================ WhatsApp
class WhatsAppDialog(QDialog):
    def __init__(self, banco: db.Banco, oid, parent=None, nota=None):
        """nota=(linha da NFS-e, caminho do PDF) envia a nota fiscal em vez do orçamento."""
        super().__init__(parent)
        self.banco, self.oid, self.nota = banco, oid, nota
        self.setWindowTitle("Enviar nota fiscal pelo WhatsApp" if nota else "Enviar orçamento pelo WhatsApp")
        self.resize(600, 560)
        cfg = banco.config()
        os_ = banco.obter_os(oid)
        self._cli = banco.obter_cliente(os_["cliente_id"]) if os_["cliente_id"] else None
        if nota:
            from .. import nfse

            dados = nfse.dados_texto_nota(banco, nota[0])
            modelo = nfse.WHATS_NFSE
        else:
            dados = envio.dados_texto(banco, oid)
            modelo = cfg.get("whats_modelo") or envio.WHATS_PADRAO
        numero, bruto = envio.telefone_cliente(banco, oid)
        self._ddd = envio._ddd_padrao(cfg)
        lay = QVBoxLayout(self)
        lay.addWidget(
            rotulo(
                f"Enviar NFS-e nº {dados['numero']} pelo WhatsApp"
                if nota
                else f"Enviar orçamento {dados['orcamento']} pelo WhatsApp",
                "titulo",
            )
        )
        c = Cartao()
        f = _form()
        self.numero = QLineEdit(bruto)
        self.numero.setPlaceholderText("(21) 99999-9999")
        self.numero.textChanged.connect(self._mostrar_numero)
        self.lbl_numero = rotulo("", "suave")
        self.salvar_no_cliente = QCheckBox("Salvar este número como WhatsApp do cliente")
        self._oferecer = bool(self._cli) and not numero
        self.salvar_no_cliente.setVisible(self._oferecer)
        self.salvar_no_cliente.setChecked(True)
        self.texto = QPlainTextEdit(envio.preencher(modelo, dados))
        self.copiar = QCheckBox("Copiar o PDF para a área de transferência (na conversa, aperte Ctrl+V para anexar)")
        self.copiar.setChecked(True)
        self.pasta = QCheckBox("Abrir também a pasta do PDF")
        f.addRow("WhatsApp do cliente", self.numero)
        f.addRow("", self.lbl_numero)
        f.addRow("", self.salvar_no_cliente)
        f.addRow("Mensagem", self.texto)
        c.lay.addLayout(f)
        c.lay.addWidget(self.copiar)
        c.lay.addWidget(self.pasta)
        lay.addWidget(c, 1)
        lay.addLayout(
            linha(
                botao(
                    "Editar texto padrão", icone="config", ao_clicar=lambda: ConfigEnvioDialog(self.banco, self).exec()
                ),
                None,
                botao("Cancelar", ao_clicar=self.reject),
                botao("Abrir WhatsApp", "sucesso", icone="whatsapp", ao_clicar=self._enviar),
            )
        )
        self._mostrar_numero()

    def _normalizado(self):
        return envio.normalizar_telefone(self.numero.text(), self._ddd)

    def _mostrar_numero(self, *_):
        n = self._normalizado()
        if n:
            self.lbl_numero.setText(f"Número que será aberto: +{n[:2]} {n[2:4]} {n[4:]}")
        elif self.numero.text().strip():
            self.lbl_numero.setText("Número inválido. Use DDD + número, ex.: (21) 99999-9999")
        else:
            self.lbl_numero.setText("Cliente sem telefone cadastrado. Digite o WhatsApp dele.")

    def _enviar(self):
        numero = self._normalizado()
        if not numero:
            aviso(self, "WhatsApp", "Informe um número de WhatsApp válido, com DDD.")
            return
        pdf = self.nota[1] if self.nota else gerar_pdf(self.banco, self.oid, self)
        if not pdf:
            return
        if self.copiar.isChecked():
            copiar_arquivo(pdf)
        if self.pasta.isChecked():
            abrir_arquivo(pdf.parent)
        if self._cli and self._oferecer and self.salvar_no_cliente.isChecked():
            self.banco.atualizar_contato_cliente(self._cli["id"], whatsapp=self.numero.text().strip())
        aberto = any(
            QDesktopServices.openUrl(QUrl(link, QUrl.TolerantMode))
            for link in envio.links_whatsapp(numero, self.texto.toPlainText())
        )
        if not aberto:
            aviso(self, "WhatsApp", "Não foi possível abrir o WhatsApp nem o navegador.")
            return
        oque = f"NFS-e nº {self.nota[0]['numero']}" if self.nota else "Orçamento"
        self.banco.registrar_envio_os(self.oid, f"{oque} enviado por WhatsApp para +{numero}")
        passos = (
            "1. Confira a mensagem e aperte Enter para enviar.\n"
            "2. Clique na caixa de mensagem e aperte Ctrl+V para colar o PDF, depois Enter."
        )
        if not self.copiar.isChecked():
            passos = (
                "1. Confira a mensagem e aperte Enter para enviar.\n"
                "2. Anexe o PDF pelo clipe (📎) e escolha o arquivo:\n" + str(pdf)
            )
        info(self, "WhatsApp aberto", f"A conversa com o cliente foi aberta.\n\n{passos}")
        self.accept()


def enviar_por_whatsapp(banco: db.Banco, oid, parent, nota=None) -> bool:
    return bool(WhatsAppDialog(banco, oid, parent, nota=nota).exec())
