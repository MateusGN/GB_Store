"""PDF da NFS-e (DANFSe) gerado a partir do XML autorizado, seguindo os blocos do leiaute da NT 008.

Desde 03/08/2026 a API oficial do DANFSe está suspensa: o próprio sistema emissor gera o PDF a partir do XML.
"""

from datetime import datetime
from pathlib import Path

from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

CINZA = colors.HexColor("#555555")
BORDA = colors.HexColor("#9a9a9a")
FUNDO = colors.HexColor("#ececec")
VERMELHO = colors.HexColor("#c8102e")
MARGEM = 10 * mm
LARGURA = A4[0] - 2 * MARGEM

OP_SN = {"1": "Não optante", "2": "Optante - MEI", "3": "Optante - ME/EPP"}
REG_AP = {
    "1": "Tributos federais e municipal pelo SN",
    "2": "Federais pelo SN e ISSQN fora do SN",
    "3": "Federais e municipal fora do SN",
}
REG_ESP = {
    "0": "Nenhum",
    "1": "Ato cooperado",
    "2": "Estimativa",
    "3": "Microempresa municipal",
    "4": "Notário ou registrador",
    "5": "Profissional autônomo",
    "6": "Sociedade de profissionais",
    "9": "Outros",
}
TRIB_ISS = {"1": "Operação tributável", "2": "Imunidade", "3": "Exportação de serviço", "4": "Não incidência"}
RET_ISS = {"1": "Não retido", "2": "Retido pelo tomador", "3": "Retido pelo intermediário"}

ROT = ParagraphStyle("rot", fontName="Helvetica", fontSize=6, leading=7, textColor=CINZA)
VAL = ParagraphStyle("val", fontName="Helvetica", fontSize=8, leading=9.6)
VAL_N = ParagraphStyle("valn", parent=VAL, fontName="Helvetica-Bold")
TIT = ParagraphStyle("tit", fontName="Helvetica-Bold", fontSize=7.5, leading=9)


def _esc(t) -> str:
    return str(t or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br/>")


def moeda(v) -> str:
    if v in (None, ""):
        return "-"
    s = f"{float(v):,.2f}"
    return "R$ " + s.replace(",", "X").replace(".", ",").replace("X", ".")


def doc_fmt(d) -> str:
    d = "".join(ch for ch in str(d or "") if ch.isalnum())
    if len(d) == 11:
        return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}"
    if len(d) == 14:
        return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}"
    return d or "-"


def cep_fmt(c) -> str:
    c = str(c or "")
    return f"{c[:5]}-{c[5:]}" if len(c) == 8 else (c or "-")


def data_hora(iso, so_data=False) -> str:
    if not iso:
        return "-"
    try:
        d = datetime.fromisoformat(iso.replace("Z", "+00:00"))
        return d.strftime("%d/%m/%Y" if so_data else "%d/%m/%Y %H:%M:%S")
    except ValueError:
        return iso


def cod_trib(c) -> str:
    c = str(c or "")
    return f"{c[:2]}.{c[2:4]}.{c[4:]}" if len(c) == 6 else (c or "-")


def nbs_fmt(c) -> str:
    c = str(c or "")
    return f"{c[0]}.{c[1:5]}.{c[5:7]}.{c[7:]}" if len(c) == 9 else (c or "-")


def _campo(rotulo, valor, negrito=False):
    return [
        Paragraph(_esc(rotulo).upper(), ROT),
        Paragraph(_esc(valor if valor not in (None, "") else "-"), VAL_N if negrito else VAL),
    ]


def _bloco(titulo, linhas, colunas=4):
    """Bloco com título e uma grade de campos (rótulo pequeno em cima, valor embaixo)."""
    w = LARGURA / colunas
    dados = [[Paragraph(_esc(titulo), TIT)] + [""] * (colunas - 1)]
    estilos = [("SPAN", (0, 0), (-1, 0)), ("BACKGROUND", (0, 0), (-1, 0), FUNDO)]
    for i, linha in enumerate(linhas, start=1):
        cel, col = [], 0
        for item in linha:
            span = item[3] if len(item) > 3 else 1
            cel.append(_campo(item[0], item[1], item[2] if len(item) > 2 else False))
            cel += [""] * (span - 1)
            if span > 1:
                estilos.append(("SPAN", (col, i), (col + span - 1, i)))
            col += span
        cel += [""] * (colunas - len(cel))
        dados.append(cel)
    t = Table(dados, colWidths=[w] * colunas)
    t.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 0.6, BORDA),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 3),
                ("RIGHTPADDING", (0, 0), (-1, -1), 3),
                ("TOPPADDING", (0, 0), (-1, -1), 1.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]
            + estilos
        )
    )
    return t


def _qr(texto, tamanho=27 * mm):
    w = QrCodeWidget(texto)
    x1, y1, x2, y2 = w.getBounds()
    d = Drawing(tamanho, tamanho, transform=[tamanho / (x2 - x1), 0, 0, tamanho / (y2 - y1), 0, 0])
    d.add(w)
    return d


def gerar_danfse(n: dict, destino: Path, cancelada=False, logo: Path | None = None) -> Path:
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    homolog = n.get("tpAmb") == "2"
    chave = n.get("chave", "")
    url = f"https://www.nfse.gov.br/ConsultaPublica/?tpc=1&chave={chave}"

    # ------------------------------------------------------------- cabeçalho
    esq = []
    if logo and Path(logo).exists():
        try:
            img = Image(str(logo))
            prop = img.imageWidth / float(img.imageHeight or 1)
            img.drawHeight = 16 * mm
            img.drawWidth = min(16 * mm * prop, 45 * mm)
            esq.append(img)
        except Exception:  # noqa: BLE001
            pass
    centro = [
        Paragraph(
            "<b>DANFSe v2.0</b>", ParagraphStyle("c1", fontName="Helvetica", fontSize=12, leading=14, alignment=1)
        ),
        Paragraph("Documento Auxiliar da NFS-e", ParagraphStyle("c2", fontSize=8.5, leading=10, alignment=1)),
    ]
    if homolog:
        centro.append(
            Paragraph(
                "<font color='#c8102e'><b>NFS-e SEM VALIDADE JURÍDICA</b></font>",
                ParagraphStyle("c3", fontSize=9, leading=11, alignment=1),
            )
        )
    dir_ = [
        Paragraph(f"<b>{_esc(n.get('xLocEmi') or '')}</b>", ParagraphStyle("d1", fontSize=8, leading=10, alignment=2)),
        Paragraph(
            "Ambiente gerador: Sistema Nacional NFS-e" if n.get("ambGer") == "2" else "Ambiente gerador: Prefeitura",
            ParagraphStyle("d2", fontSize=7, leading=9, alignment=2),
        ),
        Paragraph(
            "Tipo de ambiente: " + ("Homologação" if homolog else "Produção"),
            ParagraphStyle("d3", fontSize=7, leading=9, alignment=2),
        ),
    ]
    cab = Table([[esq or "", centro, dir_]], colWidths=[LARGURA * 0.3, LARGURA * 0.4, LARGURA * 0.3])
    cab.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("BOX", (0, 0), (-1, -1), 0.6, BORDA)]))

    chave_fmt = " ".join(chave[i : i + 4] for i in range(0, len(chave), 4))
    info_nota = Table(
        [
            [_campo("Chave de acesso da NFS-e", chave_fmt, True), "", ""],
            [
                _campo("Número da NFS-e", n.get("nNFSe"), True),
                _campo("Competência", data_hora(n.get("dCompet"), True)),
                _campo("Data e hora da emissão da NFS-e", data_hora(n.get("dhProc"))),
            ],
            [
                _campo("Número da DPS", n.get("nDPS")),
                _campo("Série da DPS", n.get("serie")),
                _campo("Data e hora da emissão da DPS", data_hora(n.get("dhEmi"))),
            ],
            [
                _campo("Situação", "Cancelada" if cancelada else "Autorizada", True),
                _campo("Finalidade", "NFS-e regular"),
                _campo("Emitente da DPS", "Prestador do serviço"),
            ],
        ],
        colWidths=[(LARGURA - 32 * mm) / 3] * 3,
    )
    info_nota.setStyle(
        TableStyle(
            [
                ("SPAN", (0, 0), (-1, 0)),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 3),
                ("TOPPADDING", (0, 0), (-1, -1), 1.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    qr = [
        _qr(url),
        Paragraph(
            "Consulte a autenticidade em nfse.gov.br/ConsultaPublica",
            ParagraphStyle("q", fontSize=5.5, leading=6.5, alignment=1),
        ),
    ]
    topo = Table([[info_nota, qr]], colWidths=[LARGURA - 32 * mm, 32 * mm])
    topo.setStyle(
        TableStyle(
            [
                ("BOX", (0, 0), (-1, -1), 0.6, BORDA),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ]
        )
    )

    # ------------------------------------------------------------- partes
    end_emit = ", ".join(
        x for x in (n.get("emit_lgr"), n.get("emit_nro"), n.get("emit_cpl"), n.get("emit_bairro")) if x
    )
    prest = _bloco(
        "PRESTADOR / FORNECEDOR",
        [
            [
                ("CNPJ / CPF / NIF", doc_fmt(n.get("emit_doc")), True),
                ("Inscrição municipal", n.get("emit_im")),
                ("Telefone", n.get("emit_fone")),
                ("E-mail", n.get("emit_email")),
            ],
            [("Nome / Nome empresarial", n.get("emit_nome"), True, 2), ("Endereço", end_emit, False, 2)],
            [
                ("Município", f"{n.get('xLocEmi') or ''} - {n.get('emit_uf') or ''}".strip(" -")),
                ("Código IBGE", n.get("emit_mun")),
                ("CEP", cep_fmt(n.get("emit_cep"))),
                ("Simples Nacional na data de competência", OP_SN.get(n.get("opSimpNac"), n.get("opSimpNac"))),
            ],
            [
                ("Regime de apuração tributária pelo SN", REG_AP.get(n.get("regApTribSN"), "-"), False, 2),
                ("Regime especial de tributação", REG_ESP.get(n.get("regEspTrib"), "-"), False, 2),
            ],
        ],
    )
    if n.get("toma_doc") or n.get("toma_nome"):
        end_toma = ", ".join(
            x for x in (n.get("toma_lgr"), n.get("toma_nro"), n.get("toma_cpl"), n.get("toma_bairro")) if x
        )
        toma = _bloco(
            "TOMADOR / ADQUIRENTE",
            [
                [
                    ("CNPJ / CPF / NIF", doc_fmt(n.get("toma_doc")), True),
                    ("Inscrição municipal", n.get("toma_im")),
                    ("Telefone", n.get("toma_fone")),
                    ("E-mail", n.get("toma_email")),
                ],
                [("Nome / Nome empresarial", n.get("toma_nome"), True, 2), ("Endereço", end_toma, False, 2)],
                [("Código IBGE do município", n.get("toma_mun")), ("CEP", cep_fmt(n.get("toma_cep")))],
            ],
        )
    else:
        toma = _bloco("TOMADOR / ADQUIRENTE", [[("", "TOMADOR DO SERVIÇO NÃO IDENTIFICADO NA NFS-e", True, 4)]])
    interm = _bloco(
        "INTERMEDIÁRIO DO SERVIÇO", [[("", "INTERMEDIÁRIO DO SERVIÇO NÃO IDENTIFICADO NA NFS-e", False, 4)]]
    )

    desc = n.get("xDescServ") or ""
    if len(desc) > 1297:
        desc = desc[:1297] + "..."
    serv = _bloco(
        "SERVIÇO PRESTADO",
        [
            [
                ("Código de tributação nacional", cod_trib(n.get("cTribNac"))),
                ("Código de tributação municipal", n.get("cTribMun") or "-"),
                ("Código NBS", nbs_fmt(n.get("cNBS"))),
                ("Local da prestação", n.get("xLocPrestacao")),
            ],
            [("Descrição do código de tributação nacional", n.get("xTribNac"), False, 4)],
            [("Descrição do serviço", desc, False, 4)],
        ],
    )
    trib_iss = n.get("tribISSQN")
    if trib_iss == "1" or not trib_iss:
        iss = _bloco(
            "TRIBUTAÇÃO MUNICIPAL (ISSQN)",
            [
                [
                    ("Tributação do ISSQN", TRIB_ISS.get(trib_iss, "-")),
                    ("Município de incidência", n.get("xLocIncid")),
                    ("Regime especial", REG_ESP.get(n.get("regEspTrib"), "-")),
                    ("Retenção do ISSQN", RET_ISS.get(n.get("tpRetISSQN"), "-")),
                ],
                [
                    ("Valor do serviço", moeda(n.get("vServ"))),
                    ("Base de cálculo", moeda(n.get("vBC"))),
                    ("Alíquota aplicada", f"{n['pAliqAplic'].replace('.', ',')}%" if n.get("pAliqAplic") else "-"),
                    ("ISSQN apurado", moeda(n.get("vISSQN"))),
                ],
            ],
        )
    else:
        iss = _bloco("TRIBUTAÇÃO MUNICIPAL (ISSQN)", [[("", "OPERAÇÃO NÃO SUJEITA AO ISSQN", False, 4)]])
    fed = _bloco(
        "TRIBUTAÇÃO FEDERAL (EXCETO CBS)",
        [
            [
                ("IRRF", moeda(n.get("vRetIRRF") or 0)),
                ("Contribuição previdenciária retida", moeda(n.get("vRetCP") or 0)),
                ("Contribuições sociais retidas", moeda(n.get("vRetCSLL") or 0)),
                ("", ""),
            ],
        ],
    )
    desconto = sum(float(n.get(k) or 0) for k in ("vDescIncond", "vDescCond"))
    total = _bloco(
        "VALOR TOTAL DA NFS-e",
        [
            [
                ("Valor do serviço", moeda(n.get("vServ"))),
                ("Descontos", moeda(desconto)),
                ("Total das retenções", moeda(n.get("vTotalRet") or 0)),
                ("Valor líquido da NFS-e", moeda(n.get("vLiq") or n.get("vServ")), True),
            ],
        ],
    )
    compl = [n.get("xInfComp")]
    if n.get("pTotTribSN"):
        compl.append(f"Tributos aproximados (Lei 12.741/2012): {n['pTotTribSN'].replace('.', ',')}% (Simples Nacional)")
    compl.append(f"Consulta: {url}")
    info = _bloco("INFORMAÇÕES COMPLEMENTARES", [[("", " | ".join(x for x in compl if x), False, 4)]])

    def pagina(c, _doc):
        if cancelada:
            c.saveState()
            c.setFont("Helvetica-Bold", 90)
            c.setFillColor(colors.Color(0.55, 0.55, 0.55, alpha=0.35))
            c.translate(A4[0] / 2, A4[1] / 2)
            c.rotate(45)
            c.drawCentredString(0, -30, "CANCELADA")
            c.restoreState()
        c.setFont("Helvetica", 6)
        c.setFillColor(CINZA)
        c.drawRightString(
            A4[0] - MARGEM, 6 * mm, "DANFSe gerado pelo Gestor de Estoque a partir do XML autorizado da NFS-e"
        )

    doc = SimpleDocTemplate(
        str(destino),
        pagesize=A4,
        leftMargin=MARGEM,
        rightMargin=MARGEM,
        topMargin=MARGEM,
        bottomMargin=MARGEM,
        title=f"NFS-e {n.get('nNFSe', '')}",
        author=n.get("emit_nome", ""),
    )
    sep = Spacer(1, 2 * mm)
    doc.build(
        [cab, sep, topo, sep, prest, sep, toma, sep, interm, sep, serv, sep, iss, sep, fed, sep, total, sep, info],
        onFirstPage=pagina,
        onLaterPages=pagina,
    )
    return destino
