"""Ícones de linha monocromáticos (SVG desenhado no próprio app)."""

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

CAMINHOS = {
    "inicio": '<path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V21h14V9.5"/><path d="M10 21v-6h4v6"/>',
    "os": '<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 4V2.8h6V4"/><path d="M8.5 10h7M8.5 14h7M8.5 18h4"/>',
    "produto": '<path d="M12 2.8 20.5 7.5v9L12 21.2 3.5 16.5v-9z"/><path d="M3.5 7.5 12 12l8.5-4.5"/><path d="M12 12v9.2"/>',
    "componente": '<circle cx="12" cy="12" r="3"/><path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1M5.3 18.7l2.1-2.1M16.6 7.4l2.1-2.1"/><circle cx="12" cy="12" r="6.5"/>',
    "clientes": '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20.5a6.5 6.5 0 0 1 13 0"/><path d="M15.5 4.6a3.5 3.5 0 0 1 0 6.8"/><path d="M18 14.3a6.5 6.5 0 0 1 3.5 6.2"/>',
    "cliente_novo": '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20.5a6.5 6.5 0 0 1 13 0"/><path d="M19 8v6M16 11h6"/>',
    "config": '<path d="M4 6h9M17 6h3M4 12h3M11 12h9M4 18h11M19 18h1"/><circle cx="15" cy="6" r="2"/><circle cx="9" cy="12" r="2"/><circle cx="17" cy="18" r="2"/>',
    "mais": '<path d="M12 5v14M5 12h14"/>',
    "editar": '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13.5 6.5l4 4"/>',
    "lixeira": '<path d="M4 7h16"/><path d="M9.5 7V4h5v3"/><path d="M6 7l1 13.5h10L18 7"/><path d="M10 11v6M14 11v6"/>',
    "pdf": '<path d="M6 2.8h8.5L19 7.3V21H6z"/><path d="M14 3v4.5h4.5"/><path d="M9 12.5h6.5M9 16.5h6.5"/>',
    "pasta": '<path d="M3 6.5A1.5 1.5 0 0 1 4.5 5H9l2 2h8.5A1.5 1.5 0 0 1 21 8.5v9a1.5 1.5 0 0 1-1.5 1.5h-15A1.5 1.5 0 0 1 3 17.5z"/>',
    "status": '<path d="M20 11a8 8 0 0 0-14.5-4.6L4 8"/><path d="M4 3.5V8h4.5"/><path d="M4 13a8 8 0 0 0 14.5 4.6L20 16"/><path d="M20 20.5V16h-4.5"/>',
    "busca": '<circle cx="11" cy="11" r="6.5"/><path d="m16 16 4.5 4.5"/>',
    "alerta": '<path d="M12 3.5 2.5 20h19z"/><path d="M12 10v4.5M12 17.3v.2"/>',
    "ok": '<circle cx="12" cy="12" r="9"/><path d="m8 12.5 2.8 2.8 5.7-5.8"/>',
    "imagem": '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="9.5" r="1.8"/><path d="m21 15.5-5-5L6.5 20"/>',
    "ficha": '<path d="M12 3 2.5 8 12 13l9.5-5z"/><path d="m2.5 12.5 9.5 5 9.5-5"/><path d="m2.5 16.5 9.5 5 9.5-5"/>',
    "ver": '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    "entrada": '<path d="M12 3.5v11"/><path d="m7 10 5 5 5-5"/><path d="M4 20h16"/>',
    "saida": '<path d="M12 15V4"/><path d="m7 8.5 5-5 5 5"/><path d="M4 20h16"/>',
    "salvar": '<path d="M5 3h11.5L20 6.5V21H5z"/><path d="M8.5 3v5h6.5V3"/><path d="M8.5 21v-7h7v7"/>',
    "backup": '<rect x="3" y="4" width="18" height="4.5" rx="1"/><path d="M5 8.5V20h14V8.5"/><path d="M10 12.5h4"/>',
    "link": '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5.5M12 7.8v.2"/>',
    "ferramenta": '<path d="M14.7 6.3a4 4 0 0 0-5.3 5.2L3.5 17.4l3.1 3.1 5.9-5.9a4 4 0 0 0 5.2-5.3l-2.5 2.5-2.6-.6-.6-2.6z"/>',
    "dinheiro": '<rect x="2.5" y="6" width="19" height="12" rx="2"/><circle cx="12" cy="12" r="2.5"/><path d="M6 9.5v5M18 9.5v5"/>',
    "historico": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/>',
    "lista": '<path d="M9 6h11M9 12h11M9 18h11"/><path d="M4 6h.5M4 12h.5M4 18h.5"/>',
    "venda": '<path d="M2.5 3.5h2.8l2.4 11.5h11l2-8H6.4"/><circle cx="9.5" cy="19.5" r="1.5"/><circle cx="17" cy="19.5" r="1.5"/>',
    "grafico": '<path d="M3.5 3.5v17h17"/><path d="M8 16.5v-5M12.5 16.5V8M17 16.5v-8"/>',
    "email": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="m3.5 6.5 8.5 6.5 8.5-6.5"/>',
    "whatsapp": '<path d="M3.5 20.5l1.3-4.2A8.5 8.5 0 1 1 8 19.4z"/><path d="M9 8.5c0 3.5 2.5 6.5 6.5 6.5l1-1.6-2-1-1 .9c-1.2-.5-2.3-1.6-2.8-2.8l.9-1-1-2z"/>',
    "estoque": '<path d="M3 21V8l9-5 9 5v13"/><path d="M7 21v-8h10v8"/><path d="M7 17h10"/>',
}

SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{cor}" '
    'stroke-width="{espessura}" stroke-linecap="round" stroke-linejoin="round">{corpo}</svg>'
)


@lru_cache(maxsize=512)
def pixmap(nome: str, cor: str = "#18181b", tamanho: int = 18, espessura: float = 1.9) -> QPixmap:
    svg = SVG.format(cor=cor, espessura=espessura, corpo=CAMINHOS.get(nome, CAMINHOS["info"]))
    render = QSvgRenderer(QByteArray(svg.encode()))
    escala = 3
    p = QPixmap(tamanho * escala, tamanho * escala)
    p.fill(Qt.transparent)
    pintor = QPainter(p)
    pintor.setRenderHint(QPainter.Antialiasing)
    render.render(pintor, QRectF(0, 0, p.width(), p.height()))
    pintor.end()
    p.setDevicePixelRatio(escala)
    return p


def icone(nome: str, cor: str = "#18181b", cor_ativo: str | None = None, tamanho: int = 18) -> QIcon:
    ic = QIcon()
    ic.addPixmap(pixmap(nome, cor, tamanho), QIcon.Normal, QIcon.Off)
    ic.addPixmap(pixmap(nome, "#a1a1aa", tamanho), QIcon.Disabled, QIcon.Off)
    if cor_ativo:
        ic.addPixmap(pixmap(nome, cor_ativo, tamanho), QIcon.Normal, QIcon.On)
        ic.addPixmap(pixmap(nome, cor_ativo, tamanho), QIcon.Active, QIcon.On)
    return ic
