"""Envio do orçamento ao cliente: e-mail (SMTP com o PDF anexo) e WhatsApp (link + PDF na área de transferência).

A senha do e-mail nunca fica em texto puro: no Windows é protegida com o DPAPI (só o mesmo usuário do Windows,
neste computador, consegue abrir). Fora do Windows usa o pacote keyring, se estiver instalado.
"""

import base64
import mimetypes
import re
import smtplib
import ssl
import sys
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from pathlib import Path
from urllib.parse import quote

from .db import Banco, numero_orcamento, numero_os

# ------------------------------------------------------------------ modelos de texto
PROVEDORES = {
    "Gmail": ("smtp.gmail.com", 587),
    "Outlook / Hotmail": ("smtp-mail.outlook.com", 587),
    "Yahoo": ("smtp.mail.yahoo.com", 465),
}

ASSUNTO_PADRAO = "Orçamento {orcamento} - {loja}"
EMAIL_PADRAO = (
    "Olá, {cliente}!\n\n"
    "Segue em anexo o orçamento {orcamento} referente a: {equipamento}.\n"
    "Valor total: {total}.\n"
    "Validade: {validade} dias.\n\n"
    "Qualquer dúvida, estamos à disposição.\n\n"
    "Atenciosamente,\n{loja}\n{loja_telefone}"
)
WHATS_PADRAO = (
    "Olá, {cliente}! Aqui é da *{loja}*.\n\n"
    "Segue o orçamento *{orcamento}* (OS {os}):\n"
    "• Equipamento: {equipamento}\n"
    "{itens}"
    "• *Total: {total}*\n"
    "• Validade: {validade} dias\n\n"
    "Vou enviar o PDF com os detalhes logo abaixo. Qualquer dúvida é só chamar!"
)

CAMPOS_TEXTO = "{cliente} {orcamento} {os} {equipamento} {total} {validade} {loja} {loja_telefone} {itens}"


def _moeda(v) -> str:
    s = f"{float(v or 0):,.2f}"
    return "R$ " + s.replace(",", "X").replace(".", ",").replace("X", ".")


def _qtd(v) -> str:
    v = float(v or 0)
    return str(int(v)) if v.is_integer() else f"{v:.2f}".replace(".", ",")


class _Dic(dict):
    def __missing__(self, chave):  # campo desconhecido no modelo fica como está
        return "{" + chave + "}"


def dados_texto(banco: Banco, oid: int) -> dict:
    os_ = banco.obter_os(oid)
    cli = banco.obter_cliente(os_["cliente_id"]) if os_["cliente_id"] else None
    cfg = banco.config()
    equip = " ".join(x for x in (os_["equipamento"], os_["marca"], os_["modelo"]) if x) or "—"
    itens = banco.itens_os(oid)
    linhas = [
        f"   - {_qtd(i['quantidade'])}x {i['descricao']}: {_moeda(i['quantidade'] * i['valor_unitario'])}"
        for i in itens[:8]
    ]
    if len(itens) > 8:
        linhas.append(f"   - ... e mais {len(itens) - 8} itens (ver PDF)")
    if os_["mao_de_obra"]:
        linhas.append(f"   - Mão de obra: {_moeda(os_['mao_de_obra'])}")
    if os_["desconto"]:
        linhas.append(f"   - Desconto: - {_moeda(os_['desconto'])}")
    return _Dic(
        cliente=(cli["nome"].split()[0] if cli and cli["nome"] else "cliente"),
        cliente_nome=(cli["nome"] if cli else ""),
        orcamento=numero_orcamento(os_),
        os=numero_os(os_["id"]),
        equipamento=equip,
        total=_moeda(os_["total"]),
        validade=os_["validade_dias"] or cfg.get("validade_padrao", "15"),
        loja=cfg.get("loja_nome", ""),
        loja_telefone=cfg.get("loja_telefone", ""),
        itens=("• Itens:\n" + "\n".join(linhas) + "\n") if linhas else "",
    )


def preencher(modelo: str, dados: dict) -> str:
    return (modelo or "").format_map(dados)


# ------------------------------------------------------------------ telefone / WhatsApp
def _ddd_padrao(cfg: dict) -> str:
    d = re.sub(r"\D", "", cfg.get("loja_telefone", "")).lstrip("0")
    if d.startswith("55") and len(d) >= 12:
        d = d[2:]
    return d[:2] if len(d) >= 10 else ""


def normalizar_telefone(tel: str, ddd_padrao: str = "") -> str | None:
    """Converte um telefone brasileiro em 55DDDNUMERO (só dígitos). Retorna None se não der."""
    d = re.sub(r"\D", "", tel or "")
    if not d:
        return None
    if (tel or "").strip().startswith("+"):
        return d if 10 <= len(d) <= 15 else None
    comecou_zero = d.startswith("0")
    d = d.lstrip("0")
    if comecou_zero and len(d) in (12, 13) and not d.startswith("55"):
        d = d[2:]  # código de operadora: 0 + XX + DDD + número
    if d.startswith("55") and len(d) in (12, 13):
        return d
    if len(d) in (10, 11):
        return "55" + d
    if len(d) in (8, 9) and ddd_padrao:
        return "55" + ddd_padrao + d
    return None


def telefone_cliente(banco: Banco, oid: int) -> tuple[str | None, str]:
    """(número normalizado ou None, telefone como está no cadastro)."""
    os_ = banco.obter_os(oid)
    cli = banco.obter_cliente(os_["cliente_id"]) if os_["cliente_id"] else None
    if not cli:
        return None, ""
    ddd = _ddd_padrao(banco.config())
    for campo in ("whatsapp", "telefone"):
        bruto = (cli[campo] or "").strip()
        for parte in re.split(r"[;/,]| e ", bruto):
            n = normalizar_telefone(parte, ddd)
            if n:
                return n, parte.strip()
    return None, (cli["whatsapp"] or cli["telefone"] or "")


def whatsapp_desktop_instalado() -> bool:
    if sys.platform != "win32":
        return False
    try:
        import winreg

        winreg.CloseKey(winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "whatsapp"))
        return True
    except OSError:
        return False


def links_whatsapp(numero: str, texto: str) -> list[str]:
    """Links para abrir a conversa: primeiro o app do WhatsApp (se instalado), depois o WhatsApp Web."""
    t = quote(texto, safe="")
    links = []
    if whatsapp_desktop_instalado():
        links.append(f"whatsapp://send?phone={numero}&text={t}")
    links.append(f"https://wa.me/{numero}?text={t}")
    return links


# ------------------------------------------------------------------ senha protegida
def _dpapi(dados: bytes, proteger: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class BLOB(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    def blob(b: bytes):
        buf = ctypes.create_string_buffer(b, len(b))
        return BLOB(len(b), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf

    crypt32, kernel32 = ctypes.windll.crypt32, ctypes.windll.kernel32
    pb = ctypes.POINTER(BLOB)
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    entrada, _b1 = blob(dados)
    entropia, _b2 = blob(b"GestorDeEstoque-smtp")
    saida = BLOB()
    if proteger:
        f = crypt32.CryptProtectData
        f.argtypes = [pb, wintypes.LPCWSTR, pb, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, pb]
        desc = "GestorDeEstoque"
    else:
        f = crypt32.CryptUnprotectData
        f.argtypes = [pb, ctypes.c_void_p, pb, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, pb]
        desc = None
    f.restype = wintypes.BOOL
    # 0x01 = CRYPTPROTECT_UI_FORBIDDEN
    if not f(ctypes.byref(entrada), desc, ctypes.byref(entropia), None, None, 0x01, ctypes.byref(saida)):
        raise OSError("Não foi possível proteger/ler a senha salva (DPAPI). Digite a senha de novo nas Configurações.")
    try:
        return ctypes.string_at(saida.pbData, saida.cbData)
    finally:
        kernel32.LocalFree(ctypes.cast(saida.pbData, ctypes.c_void_p))


_SERVICO_KEYRING = "GestorDeEstoque-smtp"


def proteger_senha(senha: str, usuario: str) -> str:
    """Valor para guardar na config. A senha em si nunca é gravada em texto puro."""
    if not senha:
        return ""
    if sys.platform == "win32":
        return "dpapi:" + base64.b64encode(_dpapi(senha.encode("utf-8"), True)).decode()
    try:
        import keyring

        keyring.set_password(_SERVICO_KEYRING, usuario, senha)
        return "keyring:" + usuario
    except Exception as e:  # noqa: BLE001
        raise OSError("Sem um cofre de senhas disponível neste sistema (instale o pacote keyring).") from e


def ler_senha(valor: str) -> str:
    if not valor:
        return ""
    tipo, _, resto = valor.partition(":")
    if tipo == "dpapi":
        return _dpapi(base64.b64decode(resto), False).decode("utf-8")
    if tipo == "keyring":
        import keyring

        return keyring.get_password(_SERVICO_KEYRING, resto) or ""
    return ""


# ------------------------------------------------------------------ e-mail
def emails_validos(texto: str) -> list[str]:
    lista = [e.strip() for e in re.split(r"[;,\s]+", texto or "") if e.strip()]
    return [e for e in lista if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", e)]


def config_email(cfg: dict) -> dict:
    return dict(
        servidor=cfg.get("smtp_servidor", "").strip(),
        porta=int(cfg.get("smtp_porta") or 587),
        usuario=cfg.get("smtp_usuario", "").strip(),
        nome=cfg.get("smtp_nome", "").strip(),
        senha_protegida=cfg.get("smtp_senha", ""),
    )


def email_configurado(cfg: dict) -> bool:
    c = config_email(cfg)
    return bool(c["servidor"] and c["usuario"] and c["senha_protegida"])


def enviar_email(
    servidor: str,
    porta: int,
    usuario: str,
    senha: str,
    para: list[str],
    assunto: str,
    corpo: str,
    anexos: list[Path] = (),
    nome_remetente: str = "",
    copia_para_mim: bool = False,
    timeout=30,
):
    msg = EmailMessage()
    msg["From"] = formataddr((nome_remetente, usuario)) if nome_remetente else usuario
    msg["To"] = ", ".join(para)
    if copia_para_mim:
        msg["Bcc"] = usuario
    msg["Subject"] = assunto
    msg["Message-ID"] = make_msgid(domain=usuario.split("@")[-1] or None)
    msg.set_content(corpo)
    for arq in anexos:
        arq = Path(arq)
        tipo, _ = mimetypes.guess_type(arq.name)
        principal, sub = (tipo or "application/octet-stream").split("/", 1)
        msg.add_attachment(arq.read_bytes(), maintype=principal, subtype=sub, filename=arq.name)
    porta = int(porta)
    try:
        _enviar_smtp(servidor, porta, usuario, senha, msg, timeout)
        return porta
    except FalhaConexao as e:
        # Antivírus/firewall/provedor às vezes bloqueiam ou derrubam uma porta: tenta a outra (587 <-> 465).
        alternativa = {587: 465, 465: 587, 25: 465}.get(porta)
        if not alternativa:
            raise
        try:
            _enviar_smtp(servidor, alternativa, usuario, senha, msg, timeout)
            return alternativa
        except FalhaConexao as e2:
            raise FalhaConexao(f"Porta {porta}: {e}\nPorta {alternativa}: {e2}") from e2


class FalhaConexao(Exception):
    """A conexão caiu/não abriu antes do login (rede, antivírus, firewall)."""


def _enviar_smtp(servidor, porta, usuario, senha, msg, timeout):
    ctx = ssl.create_default_context()
    etapa = "conectar"
    try:
        if porta == 465:
            smtp = smtplib.SMTP_SSL(servidor, porta, timeout=timeout, context=ctx)
        else:
            smtp = smtplib.SMTP(servidor, porta, timeout=timeout)
        with smtp:
            smtp.ehlo()
            if porta != 465:
                etapa = "iniciar conexão segura (STARTTLS)"
                if smtp.has_extn("starttls"):
                    smtp.starttls(context=ctx)
                    smtp.ehlo()
                elif senha:
                    raise smtplib.SMTPException(
                        "O servidor não oferece conexão segura (STARTTLS); a senha não foi "
                        "enviada. Confira a porta (Gmail: 587 ou 465)."
                    )
            if senha:
                etapa = "fazer login"
                smtp.login(usuario, senha)
            etapa = "enviar a mensagem"
            smtp.send_message(msg)
    except (
        smtplib.SMTPServerDisconnected,
        smtplib.SMTPConnectError,
        ssl.SSLError,
        ConnectionError,
        TimeoutError,
        OSError,
    ) as e:
        if isinstance(e, smtplib.SMTPResponseException) or etapa in ("fazer login", "enviar a mensagem"):
            raise
        raise FalhaConexao(f"falhou ao {etapa}: {e}") from e


def explicar_erro_email(e: Exception) -> str:
    if isinstance(e, smtplib.SMTPAuthenticationError):
        return (
            "O servidor recusou o usuário/senha.\n\nNo Gmail é preciso usar uma “senha de app” "
            "(Conta Google → Segurança → Verificação em duas etapas → Senhas de app), não a senha normal.\n"
            "Contas Outlook/Hotmail pessoais não aceitam mais esse tipo de login."
        )
    if isinstance(e, smtplib.SMTPRecipientsRefused):
        return "O servidor recusou o(s) destinatário(s). Confira o e-mail do cliente."
    if isinstance(e, FalhaConexao):
        return (
            "Não foi possível falar com o servidor de e-mail (tentei as portas 587 e 465).\n\n"
            "Isso quase sempre é um antivírus (ex.: Avast, AVG, Kaspersky, ESET com “proteção de e-mail”) ou "
            "firewall bloqueando o envio. Tente desativar a proteção de e-mail do antivírus ou liberar o "
            "programa, e confira a internet.\n\nDetalhe técnico:\n" + str(e)
        )
    if isinstance(e, smtplib.SMTPServerDisconnected):
        return (
            "O servidor de e-mail fechou a conexão no meio do envio. Tente de novo; se repetir, verifique "
            f"o antivírus/firewall.\n\n({e})"
        )
    if isinstance(e, (TimeoutError, ConnectionError, OSError)) and not isinstance(e, smtplib.SMTPException):
        return f"Não foi possível conectar ao servidor de e-mail. Confira a internet, o servidor e a porta.\n\n({e})"
    return str(e)
