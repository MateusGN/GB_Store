"""Geração do PDF de orçamento / proposta comercial (modelo CBR Motores)."""

import re
from datetime import datetime, timedelta
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import HRFlowable, Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from . import paths
from .db import Banco, numero_orcamento

VERMELHO = colors.HexColor("#c8102e")
PRETO = colors.HexColor("#111111")
CINZA = colors.HexColor("#555555")
CINZA_LINHA = colors.HexColor("#bdbdbd")
CINZA_CLARO = colors.HexColor("#f2f2f2")

MARGEM = 16 * mm


def moeda(v) -> str:
    s = f"{float(v or 0):,.2f}"
    return "R$ " + s.replace(",", "X").replace(".", ",").replace("X", ".")


def qtd_fmt(v) -> str:
    v = float(v or 0)
    return str(int(v)) if v.is_integer() else f"{v:.2f}".replace(".", ",")


def data_br(iso) -> str:
    if not iso:
        return "—"
    try:
        return datetime.strptime(iso[:10], "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        return iso


def _esc(t) -> str:
    t = str(t or "")
    return t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br/>")


def _emails(texto) -> list[str]:
    return [e.strip() for e in re.split(r"[;,\n]", texto or "") if e.strip()]


def nome_arquivo_padrao(banco: Banco, oid: int) -> Path:
    os_ = banco.obter_os(oid)
    cli = banco.obter_cliente(os_["cliente_id"]) if os_["cliente_id"] else None
    nome = re.sub(r"[^\w\- ]", "", (cli["nome"] if cli else "cliente")).strip().replace(" ", "_")[:40]
    return paths.ORCAMENTOS / f"{numero_orcamento(os_)}_{nome or 'cliente'}.pdf"


def gerar_pdf_os(banco: Banco, oid: int, destino: Path | None = None) -> Path:
    os_ = banco.obter_os(oid)
    if not os_:
        raise ValueError("Ordem de serviço não encontrada")
    cli = banco.obter_cliente(os_["cliente_id"]) if os_["cliente_id"] else None
    itens = banco.itens_os(oid)
    cfg = banco.config()
    destino = Path(destino or nome_arquivo_padrao(banco, oid))
    destino.parent.mkdir(parents=True, exist_ok=True)

    base = ParagraphStyle("base", fontName="Helvetica", fontSize=9.5, leading=13, textColor=PRETO)
    pequeno = ParagraphStyle("peq", parent=base, fontSize=8.5, leading=11, textColor=CINZA)
    emp_nome = ParagraphStyle(
        "emp", parent=base, fontName="Helvetica-Bold", fontSize=15, leading=18, alignment=TA_RIGHT
    )
    emp_info = ParagraphStyle("empi", parent=base, fontSize=8.5, leading=11.5, alignment=TA_RIGHT, textColor=CINZA)
    titulo = ParagraphStyle(
        "tit", parent=base, fontName="Helvetica-Bold", fontSize=19, leading=23, alignment=TA_CENTER, textColor=VERMELHO
    )
    subtitulo = ParagraphStyle("sub", parent=base, fontSize=9.5, alignment=TA_CENTER, textColor=CINZA)
    secao = ParagraphStyle("sec", parent=base, fontName="Helvetica-Bold", fontSize=10, leading=13, spaceBefore=7)
    cab_tab = ParagraphStyle("ct", parent=base, fontName="Helvetica-Bold", fontSize=9, textColor=colors.white)
    cel = ParagraphStyle("cel", parent=base, fontSize=9, leading=11.5)
    cel_d = ParagraphStyle("celd", parent=cel, alignment=TA_RIGHT)
    cel_c = ParagraphStyle("celc", parent=cel, alignment=TA_CENTER)

    largura = A4[0] - 2 * MARGEM
    story = []

    def titulo_secao(texto):
        return [
            Paragraph(texto.upper(), secao),
            HRFlowable(width="100%", thickness=0.5, color=CINZA_LINHA, spaceBefore=2, spaceAfter=5),
        ]

    # ---------------------------------------------------------- cabeçalho
    logo_cel = ""
    logo = paths.logo_empresa(cfg.get("loja_logo", ""))
    if logo and Path(logo).exists():
        try:
            img = Image(str(logo))
            prop = img.imageWidth / float(img.imageHeight or 1)
            img.drawHeight = 24 * mm
            img.drawWidth = min(24 * mm * prop, 55 * mm)
            img.hAlign = "LEFT"
            logo_cel = img
        except Exception:  # noqa: BLE001
            logo_cel = ""
    empresa = [Paragraph(_esc(cfg.get("loja_nome")), emp_nome)]
    endereco = cfg.get("loja_endereco") or ""
    corte = endereco.find(", ", 20)
    if len(endereco) > 60 and corte > 0:  # endereço longo: quebra em duas linhas
        endereco = endereco[:corte] + "\n" + endereco[corte + 2 :]
    for linha_txt in (
        cfg.get("loja_razao"),
        ("CNPJ: " + cfg["loja_documento"]) if cfg.get("loja_documento") else "",
        endereco,
        " | ".join(
            x
            for x in (("Tel: " + cfg["loja_telefone"]) if cfg.get("loja_telefone") else "", cfg.get("loja_email"))
            if x
        ),
    ):
        if linha_txt:
            empresa.append(Paragraph(_esc(linha_txt), emp_info))
    cab = Table([[logo_cel, empresa]], colWidths=[60 * mm, largura - 60 * mm])
    cab.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )
    story += [cab, Spacer(1, 3 * mm), HRFlowable(width="100%", thickness=2, color=VERMELHO, spaceAfter=4 * mm)]

    # -------------------------------------------------------------- título
    validade = int(os_["validade_dias"] or 0)
    emissao = datetime.now()
    sub = [f"Nº {numero_orcamento(os_)}", f"Data: {emissao.strftime('%d/%m/%Y')}"]
    if validade:
        sub.append(f"Validade: {validade} dias")
    story += [
        Paragraph("ORÇAMENTO / PROPOSTA COMERCIAL", titulo),
        Spacer(1, 1.5 * mm),
        Paragraph(" &nbsp;|&nbsp; ".join(sub), subtitulo),
        Spacer(1, 3 * mm),
    ]

    # ------------------------------------------------------------- cliente
    story += titulo_secao("Dados do cliente")
    if cli:
        linhas = [f"<b>{_esc(cli['nome'])}</b>"]
        docs = []
        if cli["documento"]:
            docs.append(
                ("CNPJ" if len(re.sub(r"\D", "", cli["documento"])) > 11 else "CPF") + ": " + _esc(cli["documento"])
            )
        if cli["ie"]:
            docs.append("IE: " + _esc(cli["ie"]))
        if docs:
            linhas.append(" | ".join(docs))
        if cli["endereco"]:
            linhas.append(_esc(cli["endereco"]))
        l2 = " – ".join(x for x in (cli["bairro"], cli["cidade"]) if x)
        if cli["cep"]:
            l2 = (l2 + " – " if l2 else "") + "CEP " + cli["cep"]
        if l2:
            linhas.append(_esc(l2))
        fones = " | ".join(x for x in (cli["telefone"], cli["whatsapp"]) if x)
        if fones:
            linhas.append("Tel: " + _esc(fones))
        emails = _emails(cli["email"])
        if emails:
            linhas.append(("E-mails: " if len(emails) > 1 else "E-mail: ") + _esc(" | ".join(emails)))
        story.append(Paragraph("<br/>".join(linhas), base))
    else:
        story.append(Paragraph("—", base))

    # -------------------------------------------------------------- objeto
    story += titulo_secao("Objeto do orçamento")
    equip = " ".join(x for x in (os_["equipamento"], os_["marca"], os_["modelo"]) if x)
    if os_["numero_serie"]:
        equip += f" (nº de série {os_['numero_serie']})"
    obj = [f"<b>Equipamento:</b> {_esc(equip) or '—'}"]
    if os_["defeito"]:
        obj.append(f"<b>Defeito relatado:</b> {_esc(os_['defeito'])}")
    obj.append(f"<b>Serviço:</b> {_esc(os_['diagnostico']) or '—'}")
    for o in obj:
        story.append(Paragraph(o, base))

    # --------------------------------------------------------------- itens
    story += titulo_secao("Itens e valores")
    dados = [[Paragraph(c, cab_tab) for c in ("Item", "Descrição", "Qtd", "Un", "Valor Unit.", "Total")]]
    subtotal = 0.0
    n = 0
    for it in itens:
        n += 1
        tot = float(it["quantidade"] or 0) * float(it["valor_unitario"] or 0)
        subtotal += tot
        dados.append(
            [
                Paragraph(str(n), cel_c),
                Paragraph(_esc(it["descricao"]), cel),
                Paragraph(qtd_fmt(it["quantidade"]), cel_c),
                Paragraph(_esc(it["unidade"] or "un"), cel_c),
                Paragraph(moeda(it["valor_unitario"]), cel_d),
                Paragraph(moeda(tot), cel_d),
            ]
        )
    mao = float(os_["mao_de_obra"] or 0)
    if mao:
        n += 1
        subtotal += mao
        dados.append(
            [
                Paragraph(str(n), cel_c),
                Paragraph("Mão de obra", cel),
                Paragraph("1", cel_c),
                Paragraph("sv", cel_c),
                Paragraph(moeda(mao), cel_d),
                Paragraph(moeda(mao), cel_d),
            ]
        )
    if len(dados) == 1:
        dados.append(["", Paragraph("Nenhum item lançado", pequeno), "", "", "", ""])
    t = Table(dados, colWidths=[12 * mm, largura - 104 * mm, 16 * mm, 14 * mm, 31 * mm, 31 * mm], repeatRows=1)
    estilo = [
        ("BACKGROUND", (0, 0), (-1, 0), VERMELHO),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LINEBELOW", (0, -1), (-1, -1), 0.5, CINZA_LINHA),
    ]
    for r in range(2, len(dados), 2):
        estilo.append(("BACKGROUND", (0, r), (-1, r), CINZA_CLARO))
    t.setStyle(TableStyle(estilo))
    story.append(t)

    # --------------------------------------------------------------- total
    desconto = float(os_["desconto"] or 0)
    total = subtotal - desconto
    if desconto:
        resumo = Table(
            [["Subtotal", moeda(subtotal)], ["Desconto", "- " + moeda(desconto)]],
            colWidths=[40 * mm, 35 * mm],
            hAlign="RIGHT",
        )
        resumo.setStyle(
            TableStyle(
                [
                    ("ALIGN", (0, 0), (-1, -1), "RIGHT"),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("TEXTCOLOR", (0, 0), (-1, -1), CINZA),
                ]
            )
        )
        story += [Spacer(1, 2 * mm), resumo]
    caixa = Table(
        [
            [
                Paragraph("<b>TOTAL DO ORÇAMENTO</b>", ParagraphStyle("tt", parent=base, fontSize=11)),
                Paragraph(
                    f"<b>{moeda(total)}</b>",
                    ParagraphStyle("tv", parent=base, fontSize=15, leading=18, textColor=VERMELHO, alignment=TA_RIGHT),
                ),
            ]
        ],
        colWidths=[largura * 0.6, largura * 0.4],
    )
    caixa.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 1.2, VERMELHO),
                ("BACKGROUND", (0, 0), (-1, -1), CINZA_CLARO),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 8),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ]
        )
    )
    story += [Spacer(1, 4 * mm), caixa]

    # ------------------------------------------------- condições comerciais
    cond = []
    if validade:
        ate = (emissao + timedelta(days=validade)).strftime("%d/%m/%Y")
        cond.append(f"<b>Validade da proposta:</b> {validade} dias (até {ate}).")
    garantia = int(os_["garantia_dias"] or 0)
    if garantia:
        cond.append(f"<b>Garantia:</b> {garantia} dias sobre o serviço executado, a partir da entrega.")
    for c in (os_["condicoes"] or "").splitlines():
        if c.strip():
            cond.append(_esc(c.strip()))
    if os_["observacoes"]:
        cond.append(f"<b>Observações:</b> {_esc(os_['observacoes'])}")
    bloco = titulo_secao("Condições comerciais") + [Paragraph("• " + c, base) for c in cond]
    if cfg.get("texto_rodape"):
        bloco += [Spacer(1, 2 * mm), Paragraph(_esc(cfg["texto_rodape"]), pequeno)]
    story.append(KeepTogether(bloco))

    # ----------------------------------------------------------- assinaturas
    rot = ParagraphStyle("ass", parent=pequeno, alignment=TA_CENTER, textColor=PRETO)
    rot2 = ParagraphStyle("ass2", parent=pequeno, alignment=TA_CENTER)
    assinatura = Table(
        [
            ["", "", ""],
            [
                Paragraph(f"<b>{_esc(cfg.get('loja_nome'))}</b>", rot),
                "",
                Paragraph(f"<b>{_esc(cli['nome']) if cli else 'Cliente'}</b>", rot),
            ],
            [Paragraph("Responsável Técnico / Comercial", rot2), "", Paragraph("Aprovação do Cliente", rot2)],
        ],
        colWidths=[largura * 0.42, largura * 0.16, largura * 0.42],
        rowHeights=[13 * mm, None, None],
    )
    assinatura.setStyle(
        TableStyle(
            [
                ("LINEBELOW", (0, 0), (0, 0), 0.7, PRETO),
                ("LINEBELOW", (2, 0), (2, 0), 0.7, PRETO),
                ("TOPPADDING", (0, 1), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 1), (-1, -1), 0),
            ]
        )
    )
    story.append(KeepTogether([Spacer(1, 4 * mm), assinatura]))

    # -------------------------------------------------------------- rodapé
    rod1 = " • ".join(
        x
        for x in (
            cfg.get("loja_nome"),
            ("CNPJ " + cfg["loja_documento"]) if cfg.get("loja_documento") else "",
            cfg.get("loja_telefone"),
            cfg.get("loja_email"),
        )
        if x
    )
    rod2 = "Documento gerado eletronicamente – válido sem assinatura física mediante confirmação por e-mail"

    def rodape(canvas, doc):
        canvas.saveState()
        canvas.setStrokeColor(VERMELHO)
        canvas.setLineWidth(1.5)
        canvas.line(MARGEM, 17 * mm, A4[0] - MARGEM, 17 * mm)
        canvas.setFillColor(CINZA)
        canvas.setFont("Helvetica", 7.5)
        canvas.drawCentredString(A4[0] / 2, 12.5 * mm, rod1)
        canvas.setFont("Helvetica-Oblique", 7)
        canvas.drawCentredString(A4[0] / 2, 9 * mm, rod2)
        if doc.page > 1 or getattr(doc, "_varias_paginas", False):
            canvas.drawRightString(A4[0] - MARGEM, 5 * mm, f"Página {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        str(destino),
        pagesize=A4,
        leftMargin=MARGEM,
        rightMargin=MARGEM,
        topMargin=11 * mm,
        bottomMargin=20 * mm,
        title=f"Orçamento {numero_orcamento(os_)}",
        author=cfg.get("loja_nome", ""),
    )
    doc.build(story, onFirstPage=rodape, onLaterPages=rodape)
    return destino
