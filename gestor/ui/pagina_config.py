"""Tela de configurações: dados da loja (aparecem no PDF) e backup."""

import shutil
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QPlainTextEdit,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from .. import db, envio, paths
from .envio_orcamento import ConfigEnvioDialog
from .nfse_ui import ConfigNFSeDialog, resumo_config
from .widgets import Cartao, ImagemLabel, abrir_arquivo, aviso, botao, cabecalho, info, linha, rotulo, secao


class PaginaConfig(QWidget):
    def __init__(self, banco: db.Banco, janela):
        super().__init__()
        self.banco, self.janela = banco, janela
        externo = QVBoxLayout(self)
        externo.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        externo.addWidget(scroll)
        corpo = QWidget()
        corpo.setObjectName("conteudo")
        scroll.setWidget(corpo)
        lay = QVBoxLayout(corpo)
        lay.setContentsMargins(28, 24, 28, 24)
        lay.setSpacing(14)
        lay.addWidget(cabecalho("Configurações", "Dados da sua loja que aparecem no PDF do orçamento."))

        h = QHBoxLayout()
        h.setSpacing(14)
        c = Cartao()
        c.lay.addWidget(secao("Dados da loja", "estoque"))
        form = QFormLayout()
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignRight)
        self.campos = {}
        for chave, texto in [
            ("loja_nome", "Nome da loja"),
            ("loja_razao", "Razão social"),
            ("loja_documento", "CNPJ / CPF"),
            ("loja_telefone", "Telefone / WhatsApp"),
            ("loja_email", "E-mail"),
            ("loja_endereco", "Endereço"),
        ]:
            e = QLineEdit()
            self.campos[chave] = e
            form.addRow(texto, e)
        self.validade = QSpinBox()
        self.validade.setRange(0, 365)
        self.validade.setSuffix(" dias")
        self.garantia = QSpinBox()
        self.garantia.setRange(0, 3650)
        self.garantia.setSuffix(" dias")
        form.addRow("Validade padrão do orçamento", self.validade)
        form.addRow("Garantia padrão do serviço", self.garantia)
        self.condicoes = QPlainTextEdit()
        self.condicoes.setFixedHeight(70)
        self.condicoes.setPlaceholderText("Uma condição por linha. Ex.: Pagamento à vista ou PIX")
        form.addRow("Condições comerciais padrão", self.condicoes)
        self.rodape = QPlainTextEdit()
        self.rodape.setFixedHeight(70)
        form.addRow("Observação geral no PDF", self.rodape)
        c.lay.addLayout(form)
        c.lay.addLayout(linha(None, botao("Salvar configurações", "primario", ao_clicar=self._salvar, icone="salvar")))
        h.addWidget(c, 3)

        c2 = Cartao()
        c2.lay.addWidget(secao("Logotipo", "imagem"))
        self.logo = ImagemLabel(160, "Sem logotipo")
        self.logo.setStyleSheet("background:#0b0b0c; border-radius:12px; color:#a1a1aa;")
        dica_logo = rotulo(
            "Se nenhuma imagem for escolhida, o programa usa o arquivo logo_cbr.png da pasta do "
            "programa (ou o logo padrão CBR).",
            "suave",
        )
        dica_logo.setWordWrap(True)
        c2.lay.addWidget(self.logo)
        c2.lay.addWidget(dica_logo)
        c2.lay.addLayout(
            linha(
                botao("Escolher imagem", ao_clicar=self._escolher_logo),
                botao("Remover", "perigo", ao_clicar=self._remover_logo),
            )
        )
        c2.lay.addStretch()
        h.addWidget(c2, 2)
        lay.addLayout(h)

        c4 = Cartao()
        c4.lay.addWidget(secao("Envio de orçamentos (e-mail e WhatsApp)", "email"))
        self.lbl_envio = rotulo("", "suave")
        self.lbl_envio.setWordWrap(True)
        c4.lay.addWidget(self.lbl_envio)
        c4.lay.addLayout(
            linha(
                botao("Configurar e-mail e mensagens", icone="config", ao_clicar=self._config_envio), esticar_fim=True
            )
        )
        lay.addWidget(c4)

        c5 = Cartao()
        c5.lay.addWidget(secao("Nota fiscal de serviço (NFS-e)", "dinheiro"))
        self.lbl_nfse = rotulo("", "suave")
        self.lbl_nfse.setWordWrap(True)
        c5.lay.addWidget(self.lbl_nfse)
        c5.lay.addLayout(
            linha(botao("Configurar nota fiscal", icone="config", ao_clicar=self._config_nfse), esticar_fim=True)
        )
        lay.addWidget(c5)

        c3 = Cartao()
        c3.lay.addWidget(secao("Dados e backup", "salvar"))
        txt = rotulo(
            f"Todos os dados (banco, fotos, fichas e PDFs) ficam na pasta:<br><b>{paths.DADOS}</b><br>"
            "Faça backups regularmente, por exemplo num pendrive ou no Google Drive.",
            "suave",
        )
        txt.setTextFormat(Qt.RichText)
        txt.setWordWrap(True)
        c3.lay.addWidget(txt)
        c3.lay.addLayout(
            linha(
                botao("Abrir pasta de dados", ao_clicar=lambda: abrir_arquivo(paths.DADOS), icone="pasta"),
                botao("Fazer backup (.zip)", "sucesso", ao_clicar=self._backup, icone="backup"),
                esticar_fim=True,
            )
        )
        lay.addWidget(c3)
        lay.addStretch()

    def atualizar(self):
        cfg = self.banco.config()
        for k, e in self.campos.items():
            e.setText(cfg.get(k, ""))
        self.validade.setValue(int(cfg.get("validade_padrao") or 0))
        self.garantia.setValue(int(cfg.get("garantia_padrao") or 0))
        self.rodape.setPlainText(cfg.get("texto_rodape", ""))
        self.condicoes.setPlainText(cfg.get("condicoes_padrao", ""))
        self._logo = cfg.get("loja_logo", "")
        self.logo.definir(paths.logo_empresa(self._logo))
        conta = envio.config_email(cfg)
        if envio.email_configurado(cfg):
            self.lbl_envio.setText(
                f"Orçamentos por e-mail saem de {conta['usuario']} ({conta['servidor']}). "
                "O WhatsApp usa o telefone do cadastro do cliente."
            )
        else:
            self.lbl_envio.setText(
                "E-mail de envio ainda não configurado. O WhatsApp já funciona com o telefone do cadastro do cliente."
            )
        try:
            from .. import nfse

            nfse.preparar_banco(self.banco)
            self.lbl_nfse.setText(resumo_config(self.banco.config()))
        except Exception as e:  # noqa: BLE001
            self.lbl_nfse.setText(f"Erro ao ler a configuração da nota fiscal: {e}")

    def _salvar(self):
        dados = {k: e.text().strip() for k, e in self.campos.items()}
        dados.update(
            validade_padrao=str(self.validade.value()),
            garantia_padrao=str(self.garantia.value()),
            texto_rodape=self.rodape.toPlainText().strip(),
            loja_logo=self._logo,
            condicoes_padrao=self.condicoes.toPlainText().strip(),
        )
        self.banco.salvar_config(dados)
        self.janela.atualizar_marca()
        info(self, "Configurações", "Configurações salvas com sucesso!")

    def _config_envio(self):
        if ConfigEnvioDialog(self.banco, self).exec():
            self.atualizar()

    def _config_nfse(self):
        if ConfigNFSeDialog(self.banco, self).exec():
            self.atualizar()

    def _escolher_logo(self):
        arq, _ = QFileDialog.getOpenFileName(
            self, "Escolher logotipo", str(Path.home()), "Imagens (*.png *.jpg *.jpeg *.bmp)"
        )
        if arq:
            nome = "logo" + Path(arq).suffix.lower()
            for antigo in paths.LOGO.glob("logo.*"):
                antigo.unlink(missing_ok=True)
            shutil.copy2(arq, paths.LOGO / nome)
            self._logo = nome
            self.logo.definir(paths.LOGO / nome)
            self.banco.salvar_config({"loja_logo": nome})
            self.janela.atualizar_marca()

    def _remover_logo(self):
        self._logo = ""
        self.banco.salvar_config({"loja_logo": ""})
        self.logo.definir(paths.logo_empresa(""))
        self.janela.atualizar_marca()

    def _backup(self):
        padrao = Path.home() / f"backup_gestor_{datetime.now():%Y-%m-%d_%H%M}.zip"
        destino, _ = QFileDialog.getSaveFileName(self, "Salvar backup", str(padrao), "Arquivo ZIP (*.zip)")
        if not destino:
            return
        try:
            self.banco.con.commit()
            base = str(Path(destino).with_suffix(""))
            shutil.make_archive(base, "zip", paths.DADOS)
            info(self, "Backup", f"Backup salvo em:\n{base}.zip")
        except Exception as e:  # noqa: BLE001
            aviso(self, "Erro no backup", str(e))
