"""Emissão de NFS-e pelo padrão nacional (Sistema Nacional NFS-e / Sefin Nacional).

Como funciona:
1. monta a DPS (Declaração de Prestação de Serviço) em XML, no leiaute oficial (versão 1.01, NT 009);
2. assina o XML com o certificado A1 (.pfx) da empresa (XMLDSig RSA-SHA256, sem prefixo "ds:");
3. compacta (GZip) + Base64 e envia por HTTPS com o próprio certificado (mTLS) para a Sefin Nacional;
4. a resposta traz a chave de acesso e o XML oficial da NFS-e; o PDF (DANFSe) é gerado pelo programa a partir
   desse XML, porque a API oficial do DANFSe foi suspensa pela NT 008.

O certificado e a senha nunca saem deste computador: a senha fica protegida pelo Windows (DPAPI), igual à senha
do e-mail, e o arquivo .pfx é lido direto do caminho escolhido nas Configurações.

Precisa dos pacotes "cryptography" e "lxml" (requirements.txt).
"""

import base64
import copy
import gzip
import hashlib
import json
import os
import re
import secrets
import ssl
import tempfile
import unicodedata
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from . import cert_windows, envio, paths
from .db import Banco, agora, numero_os

NS = "http://www.sped.fazenda.gov.br/nfse"
DS = "http://www.w3.org/2000/09/xmldsig#"
VERSAO = "1.01"
# o leiaute muda de versão com as notas técnicas; se a Sefin recusar a versão (E1235 / TVerNFSe) o programa
# tenta as outras e guarda a que funcionou em config["nfse_versao_<ambiente>"]
VERSOES = ("1.01", "1.02", "1.00")
VER_APLIC = "GestorEstoque-1.0"
FUSO = timezone(timedelta(hours=-3))  # horário de Brasília (sem horário de verão)

AMBIENTES = {"homologacao": "Homologação (testes, sem valor fiscal)", "producao": "Produção (nota de verdade)"}
URLS = {
    "homologacao": "https://sefin.producaorestrita.nfse.gov.br/SefinNacional",
    "producao": "https://sefin.nfse.gov.br/SefinNacional",
}

# opções que o contador informa (valores do leiaute oficial)
OP_SIMPLES = {
    "1": "Não optante pelo Simples Nacional",
    "2": "MEI (Microempreendedor Individual)",
    "3": "Simples Nacional - ME/EPP",
}
REG_AP_SN = {
    "1": "Tributos federais e ISS pelo Simples Nacional",
    "2": "Federais pelo SN e ISS por fora do SN",
    "3": "Federais e ISS por fora do SN",
}
REG_ESPECIAL = {
    "0": "Nenhum",
    "1": "Ato cooperado (cooperativa)",
    "2": "Estimativa",
    "3": "Microempresa municipal",
    "4": "Notário ou registrador",
    "5": "Profissional autônomo",
    "6": "Sociedade de profissionais",
    "9": "Outros",
}
MOTIVOS_CANCELAMENTO = {"1": "Erro na emissão", "2": "Serviço não prestado", "9": "Outros"}

# chaves na tabela config
CONFIG_PADRAO = {
    "nfse_ambiente": "homologacao",
    "nfse_cert_origem": "windows",  # "windows" (instalado, como o navegador) ou "arquivo" (.pfx)
    "nfse_cert_thumb": "",
    "nfse_pfx": "",
    "nfse_pfx_senha": "",
    "nfse_cnpj": "",
    "nfse_im": "",
    "nfse_municipio": "3302502",  # Magé - RJ
    "nfse_op_simples": "3",
    "nfse_reg_ap_sn": "1",
    "nfse_reg_especial": "0",
    "nfse_ctribnac": "",
    "nfse_ctribmun": "",
    "nfse_nbs": "",
    "nfse_aliquota": "",
    "nfse_trib_aprox_sn": "",
    "nfse_serie": "1",
    "nfse_valor": "total",  # total da OS ou "servicos" (sem peças do estoque)
    "nfse_url_homologacao": "",
    "nfse_url_producao": "",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS nfse(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    os_id INTEGER REFERENCES ordens_servico(id) ON DELETE SET NULL,
    ambiente TEXT NOT NULL, serie TEXT NOT NULL, numero_dps INTEGER NOT NULL, id_dps TEXT NOT NULL,
    situacao TEXT NOT NULL, chave TEXT, numero TEXT, valor REAL, tomador TEXT,
    criada_em TEXT, emitida_em TEXT, arquivo_xml TEXT, arquivo_pdf TEXT,
    cancelada_em TEXT, motivo_cancelamento TEXT);
CREATE INDEX IF NOT EXISTS idx_nfse_os ON nfse(os_id);
"""
# situações
PENDENTE, AUTORIZADA, CANCELADA = "Pendente", "Autorizada", "Cancelada"


class ErroNFSe(Exception):
    """Erro com mensagem pronta para mostrar ao usuário."""

    def __init__(self, mensagem, detalhes=None, rejeitada=False):
        super().__init__(mensagem)
        self.detalhes = detalhes or []
        self.rejeitada = rejeitada  # a Sefin respondeu e recusou (dá para corrigir e tentar de novo)


# ======================================================================== banco
def preparar_banco(banco: Banco):
    banco.con.executescript(SCHEMA)
    for k, v in CONFIG_PADRAO.items():
        banco.con.execute("INSERT OR IGNORE INTO config(chave, valor) VALUES(?, ?)", (k, v))
    cfg = banco.config()
    if not cfg.get("nfse_cnpj"):
        doc = so_digitos(cfg.get("loja_documento", ""))
        if len(doc) == 14:
            banco.con.execute("UPDATE config SET valor=? WHERE chave='nfse_cnpj'", (doc,))
    banco.con.commit()


def notas_da_os(banco: Banco, oid):
    preparar_banco(banco)
    return banco.con.execute("SELECT * FROM nfse WHERE os_id=? ORDER BY id DESC", (oid,)).fetchall()


def nota_ativa(banco: Banco, oid, ambiente: str | None = None):
    """Nota autorizada (não cancelada) da OS no ambiente atual (homologação/produção), se houver."""
    ambiente = ambiente or banco.config().get("nfse_ambiente", "homologacao")
    for n in notas_da_os(banco, oid):
        if n["situacao"] == AUTORIZADA and n["ambiente"] == ambiente:
            return n
    return None


def obter_nota(banco: Banco, nid):
    preparar_banco(banco)
    return banco.con.execute("SELECT * FROM nfse WHERE id=?", (nid,)).fetchone()


def os_com_nota(banco: Banco) -> set:
    """OS com nota autorizada no ambiente atual."""
    preparar_banco(banco)
    amb = banco.config().get("nfse_ambiente", "homologacao")
    return {
        r[0]
        for r in banco.con.execute("SELECT DISTINCT os_id FROM nfse WHERE situacao=? AND ambiente=?", (AUTORIZADA, amb))
    }


def pasta_notas() -> Path:
    p = paths.DADOS / "notas_fiscais"
    p.mkdir(parents=True, exist_ok=True)
    return p


# ======================================================================== utilidades
def so_digitos(t) -> str:
    return re.sub(r"\D", "", str(t or ""))


def cpf_valido(c: str) -> bool:
    c = so_digitos(c)
    if len(c) != 11 or c == c[0] * 11:
        return False
    for n in (9, 10):
        s = sum(int(c[i]) * (n + 1 - i) for i in range(n))
        if (s * 10 % 11) % 10 != int(c[n]):
            return False
    return True


def cnpj_valido(c: str) -> bool:
    c = so_digitos(c)
    if len(c) != 14 or c == c[0] * 14:
        return False
    for n in (12, 13):
        pesos = list(range(n - 7, 1, -1)) + list(range(9, 1, -1))
        s = sum(int(c[i]) * pesos[i] for i in range(n))
        d = 11 - s % 11
        if (0 if d >= 10 else d) != int(c[n]):
            return False
    return True


def formatar_doc(d: str) -> str:
    d = so_digitos(d)
    if len(d) == 11:
        return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}"
    if len(d) == 14:
        return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}"
    return d


def dec2(v) -> str:
    return str(Decimal(str(v or 0)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def texto_xml(t, limite) -> str:
    """Texto limpo para o XML: sem caracteres de controle, espaços normalizados e no tamanho máximo."""
    t = unicodedata.normalize("NFC", str(t or ""))
    t = "".join(ch for ch in t if ch in "\n\t" or unicodedata.category(ch)[0] != "C")
    t = re.sub(r"[ \t]+", " ", t).strip()
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t[:limite].strip()


def separar_endereco(endereco: str) -> tuple[str, str, str]:
    """'Rua X, 123 - fundos' -> ('Rua X', '123', 'fundos'). Sem número: ('Rua X', 'S/N', '')."""
    e = (endereco or "").strip()
    m = re.match(r"^(.*?)[,\s]+(?:n[º°o.]*\s*)?(\d+[A-Za-z]?)\b\s*(?:[-,/]\s*(.*))?$", e, re.I)
    if m and m.group(1).strip():
        return m.group(1).strip(" ,-"), m.group(2), (m.group(3) or "").strip()
    return e, "S/N", ""


def consultar_cep(cep: str, timeout=10) -> dict:
    """Busca o endereço e o código IBGE do município no ViaCEP. Levanta ErroNFSe se não achar."""
    cep = so_digitos(cep)
    if len(cep) != 8:
        raise ErroNFSe("CEP inválido: use 8 números.")
    try:
        with urllib.request.urlopen(f"https://viacep.com.br/ws/{cep}/json/", timeout=timeout) as r:
            dados = json.loads(r.read().decode("utf-8"))
    except Exception as e:  # noqa: BLE001
        raise ErroNFSe(f"Não foi possível consultar o CEP (internet?).\n\n{e}") from e
    if dados.get("erro") or not dados.get("ibge"):
        raise ErroNFSe(f"CEP {cep} não encontrado.")
    return dados


# ======================================================================== certificado
@dataclass
class Certificado:
    chave: object
    cert: object
    cadeia: list
    cnpj: str
    titular: str
    validade: datetime
    thumb: str = ""  # preenchido = certificado instalado no Windows (a chave fica lá)

    @property
    def vencido(self) -> bool:
        return self.validade < datetime.now(timezone.utc)

    def assinar_dados(self, dados: bytes) -> bytes:
        """RSA PKCS#1 v1.5 + SHA-256."""
        if self.thumb:
            try:
                return cert_windows.assinar(self.thumb, dados)
            except cert_windows.ErroCertWindows as e:
                raise ErroNFSe(str(e)) from e
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import padding

        return self.chave.sign(dados, padding.PKCS1v15(), hashes.SHA256())


def _cryptography():
    try:
        from cryptography import x509  # noqa: F401
        from cryptography.hazmat.primitives.serialization import pkcs12  # noqa: F401
    except ImportError as e:
        raise ErroNFSe(
            "Falta instalar o pacote 'cryptography' para usar o certificado digital.\n\n"
            "Rode o instalar.bat de novo (ou, na versão .exe, gere o programa de novo)."
        ) from e


def carregar_certificado(caminho: str, senha: str) -> Certificado:
    _cryptography()
    from cryptography.hazmat.primitives.serialization import pkcs12

    arq = Path(caminho or "")
    if not caminho or not arq.is_file():
        raise ErroNFSe("Arquivo do certificado (.pfx) não encontrado. Confira o caminho nas Configurações > NFS-e.")
    try:
        chave, cert, cadeia = pkcs12.load_key_and_certificates(arq.read_bytes(), (senha or "").encode("utf-8"))
    except ValueError as e:
        raise ErroNFSe(
            "Não foi possível abrir o certificado: a senha está errada ou o arquivo não é um .pfx válido."
        ) from e
    if chave is None or cert is None:
        raise ErroNFSe(
            'O arquivo .pfx não contém a chave privada. Exporte de novo marcando "exportar a chave privada".'
        )
    return _montar_certificado(cert, chave, list(cadeia or []))


def _montar_certificado(cert, chave, cadeia, thumb="") -> Certificado:
    from cryptography.x509.oid import NameOID

    nomes = cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)
    titular = nomes[0].value if nomes else cert.subject.rfc4514_string()
    cnpj = ""
    m = re.search(r":(\d{14})\b", titular)
    if m:
        cnpj = m.group(1)
    else:  # e-CNPJ ICP-Brasil: CNPJ no otherName 2.16.76.1.3.3 do SubjectAltName
        try:
            from cryptography import x509

            san = cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
            for o in san:
                if isinstance(o, x509.OtherName) and o.type_id.dotted_string == "2.16.76.1.3.3":
                    d = so_digitos(o.value.decode("latin-1", "ignore"))
                    cnpj = d[-14:] if len(d) >= 14 else ""
        except Exception:  # noqa: BLE001
            pass
    validade = getattr(cert, "not_valid_after_utc", None) or cert.not_valid_after.replace(tzinfo=timezone.utc)
    return Certificado(chave, cert, cadeia, cnpj, titular.split(":")[0], validade, thumb)


def certificados_windows() -> list[Certificado]:
    """Certificados com chave privada instalados no Windows (e-CNPJ primeiro, os vencidos por último)."""
    _cryptography()
    from cryptography import x509

    try:
        lista = cert_windows.listar()
    except cert_windows.ErroCertWindows as e:
        raise ErroNFSe(str(e)) from e
    saida = []
    for c in lista:
        try:
            saida.append(_montar_certificado(x509.load_der_x509_certificate(c["der"]), None, [], c["thumb"]))
        except Exception:  # noqa: BLE001 - certificado que a biblioteca não lê: ignora
            pass
    saida.sort(key=lambda c: (not c.cnpj, c.vencido, c.titular))
    return saida


def certificado_windows(thumb: str) -> Certificado:
    _cryptography()
    from cryptography import x509

    if not thumb:
        raise ErroNFSe("Escolha o certificado do Windows em Configurações > Nota fiscal (NFS-e).")
    try:
        der = cert_windows.obter_der(thumb)
    except cert_windows.ErroCertWindows as e:
        raise ErroNFSe(str(e)) from e
    return _montar_certificado(x509.load_der_x509_certificate(der), None, [], thumb)


def certificado_da_config(cfg: dict) -> Certificado:
    if cfg.get("nfse_cert_origem") == "windows":
        return certificado_windows(cfg.get("nfse_cert_thumb", ""))
    try:
        senha = envio.ler_senha(cfg.get("nfse_pfx_senha", ""))
    except OSError as e:
        raise ErroNFSe(
            "Não foi possível ler a senha do certificado salva. Digite a senha de novo em "
            "Configurações > Nota fiscal (NFS-e)."
        ) from e
    return carregar_certificado(cfg.get("nfse_pfx", ""), senha)


# ======================================================================== XML + assinatura
def _lxml():
    try:
        from lxml import etree
    except ImportError as e:
        raise ErroNFSe(
            "Falta instalar o pacote 'lxml' para montar a nota fiscal.\n\n"
            "Rode o instalar.bat de novo (ou, na versão .exe, gere o programa de novo)."
        ) from e
    return etree


def _sub(pai, tag, texto=None):
    etree = _lxml()
    el = etree.SubElement(pai, f"{{{NS}}}{tag}")
    if texto is not None:
        el.text = str(texto)
    return el


def _c14n(el) -> bytes:
    """C14N 1.0 de um elemento. Copia para um documento próprio antes: o c14n de subárvore do libxml2 escreve
    xmlns="" errado em alguns filhos quando o elemento pai usa outro namespace padrão."""
    etree = _lxml()
    return etree.tostring(copy.deepcopy(el), method="c14n")


def assinar(xml: bytes, cert: Certificado) -> bytes:
    """Assinatura XMLDSig envelopada do primeiro elemento com atributo Id (infDPS / infPedReg).

    RSA-SHA256, digest SHA-256, C14N 1.0, Signature sem prefixo como último filho da raiz.
    """
    etree = _lxml()
    from cryptography.hazmat.primitives import serialization

    raiz = etree.fromstring(xml, etree.XMLParser(remove_blank_text=True, resolve_entities=False, no_network=True))
    alvo = raiz[0]
    ident = alvo.get("Id")
    c14n = "http://www.w3.org/TR/2001/REC-xml-c14n-20010315"
    digest = base64.b64encode(hashlib.sha256(_c14n(alvo)).digest()).decode()

    def ds(pai, tag, texto=None, **attrs):
        el = etree.SubElement(pai, f"{{{DS}}}{tag}", **attrs)
        if texto is not None:
            el.text = texto
        return el

    sig = etree.SubElement(raiz, f"{{{DS}}}Signature", nsmap={None: DS})
    si = ds(sig, "SignedInfo")
    ds(si, "CanonicalizationMethod", Algorithm=c14n)
    ds(si, "SignatureMethod", Algorithm="http://www.w3.org/2001/04/xmldsig-more#rsa-sha256")
    ref = ds(si, "Reference", URI=f"#{ident}")
    tr = ds(ref, "Transforms")
    ds(tr, "Transform", Algorithm="http://www.w3.org/2000/09/xmldsig#enveloped-signature")
    ds(tr, "Transform", Algorithm=c14n)
    ds(ref, "DigestMethod", Algorithm="http://www.w3.org/2001/04/xmlenc#sha256")
    ds(ref, "DigestValue", digest)
    assinatura = cert.assinar_dados(_c14n(si))
    ds(sig, "SignatureValue", base64.b64encode(assinatura).decode())
    ki = ds(sig, "KeyInfo")
    x5 = ds(ki, "X509Data")
    der = cert.cert.public_bytes(serialization.Encoding.DER)
    ds(x5, "X509Certificate", base64.b64encode(der).decode())
    return etree.tostring(raiz, xml_declaration=True, encoding="UTF-8")


# ======================================================================== dados da nota
@dataclass
class Tomador:
    nome: str = ""
    documento: str = ""
    email: str = ""
    telefone: str = ""
    cep: str = ""
    municipio: str = ""  # código IBGE (7 dígitos)
    logradouro: str = ""
    numero: str = ""
    complemento: str = ""
    bairro: str = ""
    informar_endereco: bool = False


@dataclass
class DadosNota:
    os_id: int
    valor: Decimal
    descricao: str
    tomador: Tomador
    competencia: str  # AAAA-MM-DD
    iss_retido: bool = False
    info_complementar: str = ""


def _valor_os(banco: Banco, oid, modo: str) -> Decimal:
    os_ = banco.obter_os(oid)
    if modo == "servicos":
        itens = banco.itens_os(oid)
        servicos = sum(
            Decimal(str(i["quantidade"] or 0)) * Decimal(str(i["valor_unitario"] or 0))
            for i in itens
            if not i["componente_id"]
        )
        v = servicos + Decimal(str(os_["mao_de_obra"] or 0)) - Decimal(str(os_["desconto"] or 0))
    else:
        v = Decimal(str(os_["total"] or 0))
    return max(v, Decimal("0")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def descricao_padrao(banco: Banco, oid) -> str:
    os_ = banco.obter_os(oid)
    equip = " ".join(x for x in (os_["equipamento"], os_["marca"], os_["modelo"]) if x)
    partes = [f"Serviço de manutenção/conserto{(' de ' + equip) if equip else ''}"]
    if os_["numero_serie"]:
        partes[0] += f" (nº série {os_['numero_serie']})"
    partes[0] += f", conforme Ordem de Serviço nº {numero_os(oid)}."
    if os_["diagnostico"]:
        partes.append(f"Serviço executado: {os_['diagnostico'].strip()}")
    itens = banco.itens_os(oid)
    if itens:
        lista = "; ".join(f"{envio._qtd(i['quantidade'])} {i['unidade'] or 'un'} {i['descricao']}" for i in itens)
        partes.append(f"Itens: {lista}.")
    return texto_xml("\n".join(partes), 2000)


def dados_iniciais(banco: Banco, oid) -> DadosNota:
    """Dados sugeridos para a prévia (o usuário pode editar antes de emitir)."""
    preparar_banco(banco)
    cfg = banco.config()
    os_ = banco.obter_os(oid)
    cli = banco.obter_cliente(os_["cliente_id"]) if os_["cliente_id"] else None
    t = Tomador()
    if cli:
        logr, num, compl = separar_endereco(cli["endereco"] or "")
        t = Tomador(
            nome=cli["nome"] or "",
            documento=so_digitos(cli["documento"]),
            email=cli["email"] or "",
            telefone=so_digitos(cli["whatsapp"] or cli["telefone"])[:20],
            cep=so_digitos(cli["cep"]),
            logradouro=logr,
            numero=num,
            complemento=compl,
            bairro=cli["bairro"] or "",
        )
        t.informar_endereco = len(t.cep) == 8 and bool(t.logradouro)
    return DadosNota(
        os_id=oid,
        valor=_valor_os(banco, oid, cfg.get("nfse_valor", "total")),
        descricao=descricao_padrao(banco, oid),
        tomador=t,
        competencia=datetime.now(FUSO).strftime("%Y-%m-%d"),
        info_complementar=f"OS {numero_os(oid)}",
    )


def validar(cfg: dict, d: DadosNota) -> list[str]:
    """Problemas que impedem a emissão (lista vazia = ok)."""
    erros = []
    cnpj = so_digitos(cfg.get("nfse_cnpj"))
    if not cnpj_valido(cnpj):
        erros.append("CNPJ da empresa inválido (Configurações > Nota fiscal).")
    if not re.fullmatch(r"\d{7}", cfg.get("nfse_municipio", "")):
        erros.append("Código IBGE do município da empresa inválido (7 números).")
    if not re.fullmatch(r"\d{6}", so_digitos(cfg.get("nfse_ctribnac"))):
        erros.append("Código de tributação nacional inválido (6 números, ex.: 14.01.01).")
    nbs = so_digitos(cfg.get("nfse_nbs"))
    if nbs and len(nbs) != 9:
        erros.append("Código NBS inválido (9 números).")
    if not (cfg.get("nfse_cert_thumb") if cfg.get("nfse_cert_origem") == "windows" else cfg.get("nfse_pfx")):
        erros.append("Certificado digital não configurado.")
    if d.valor <= 0:
        erros.append("O valor do serviço precisa ser maior que zero.")
    if not d.descricao.strip():
        erros.append("Descreva o serviço prestado.")
    t = d.tomador
    doc = so_digitos(t.documento)
    if doc:
        if len(doc) == 11 and not cpf_valido(doc):
            erros.append("CPF do cliente inválido.")
        elif len(doc) == 14 and not cnpj_valido(doc):
            erros.append("CNPJ do cliente inválido.")
        elif len(doc) not in (11, 14):
            erros.append("CPF/CNPJ do cliente deve ter 11 ou 14 números.")
        if not t.nome.strip():
            erros.append("Informe o nome do cliente.")
    elif t.informar_endereco:
        erros.append("Para informar o endereço do cliente, informe também o CPF/CNPJ.")
    if doc and doc == so_digitos(cfg.get("nfse_cnpj")):
        erros.append("O cliente não pode ser a própria empresa (mesmo CNPJ).")  # E0202
    if d.iss_retido and len(doc) != 14:
        erros.append("ISS retido só vale quando o cliente é empresa (CNPJ).")  # E0204/E0655
    if len(doc) == 14 and not t.informar_endereco:
        erros.append('Para cliente com CNPJ o endereço é obrigatório: marque "Informar endereço".')  # E0235/E0241
    if t.informar_endereco and doc:
        if len(so_digitos(t.cep)) != 8:
            erros.append("CEP do cliente inválido.")
        if not re.fullmatch(r"\d{7}", so_digitos(t.municipio)):
            erros.append("Código IBGE do município do cliente inválido (use o botão Buscar CEP).")
        if not t.logradouro.strip() or not t.bairro.strip():
            erros.append("Endereço do cliente incompleto (rua e bairro).")
    op = cfg.get("nfse_op_simples", "3")
    reg_esp = cfg.get("nfse_reg_especial", "0") or "0"
    aliq = _numero_cfg(cfg, "nfse_aliquota")
    if aliq:
        try:
            if not (0 < Decimal(aliq) <= 5):
                raise ValueError
        except Exception:  # noqa: BLE001
            erros.append("Alíquota do ISS inválida: de 0,01 a 5 (ex.: 2 ou 3,5).")  # E0595
    if d.iss_retido and op == "3" and not aliq:
        erros.append(
            "Com ISS retido é obrigatório informar a alíquota do ISS (Configurações > Nota fiscal). "
            "No Simples o mínimo é 1,8%."
        )  # E0621/E0628
    if d.iss_retido and (op == "2" or reg_esp != "0"):
        erros.append("MEI ou empresa com regime especial não pode ter ISS retido.")  # E0583/E0588
    if op == "3" and (cfg.get("nfse_reg_ap_sn") or "1") == "1" and reg_esp != "0":
        erros.append('No Simples (ME/EPP) com apuração pelo Simples, o regime especial deve ser "Nenhum".')  # E0175
    if op == "2" and reg_esp != "0":
        erros.append('MEI não tem regime especial: escolha "Nenhum".')  # E0174
    if op == "3" and reg_esp == "0":
        aprox = _numero_cfg(cfg, "nfse_trib_aprox_sn")
        try:
            ok = aprox and 0 <= Decimal(aprox) < 100
        except Exception:  # noqa: BLE001
            ok = False
        if not ok:
            erros.append(
                'Informe o percentual de tributos do Simples Nacional em "Tributos aproximados (%)" '
                "(Configurações > Nota fiscal; ex.: 6,00 — o contador confirma)."
            )  # E0712
    serie = int(so_digitos(cfg.get("nfse_serie")) or "1")
    if not 1 <= serie <= 49999:
        erros.append("Série da DPS deve ficar entre 1 e 49999.")  # E0010
    if d.competencia > datetime.now(FUSO).strftime("%Y-%m-%d"):
        erros.append("A data de competência não pode ser no futuro.")  # E0015
    return erros


def id_dps(municipio: str, cnpj: str, serie: str, numero: int) -> str:
    return f"DPS{municipio}2{so_digitos(cnpj):0>14}{int(serie):05d}{int(numero):015d}"


# variante do leiaute = (versão, indDest direto no infDPS?). Os pacotes XSD de 24/11/2026 em diante pedem
# <indDest> logo depois do tomador; os anteriores não aceitam. O programa descobre e guarda a que a Sefin aceita.
VARIANTES = [(v, i) for v in VERSOES for i in (False, True)]


def variante_leiaute(cfg: dict, ambiente: str) -> tuple[str, bool]:
    v, _, ind = (cfg.get(f"nfse_versao_{ambiente}") or "").partition("|")
    return (v if v in VERSOES else VERSAO), ind == "d"


def versao_leiaute(cfg: dict, ambiente: str) -> str:
    return variante_leiaute(cfg, ambiente)[0]


def _versao_recusada(erro: "ErroNFSe") -> bool:
    """Recusa por causa da variante do leiaute (versão ou posição do indDest), não por dado da nota."""
    return any(
        "TVerNFSe" in m or ("versao" in m and "E1235" in m) or ("indDest" in m and "E1235" in m) for m in erro.detalhes
    )


def montar_dps(
    cfg: dict,
    d: DadosNota,
    ambiente: str,
    serie: str,
    numero: int,
    agora_br: datetime | None = None,
    versao: str = VERSAO,
    ind_dest: bool = False,
    ajustes: dict | None = None,
) -> bytes:
    """Monta a DPS seguindo o leiaute e as regras de negócio do Anexo I (v1.02 de 08/12/2026).

    `ajustes` vem da própria resposta da Sefin (ver AJUSTES): mandar ou não a IM e a alíquota, que dependem
    do cadastro da empresa no município (CNC) e de o convênio do município estar ativo."""
    etree = _lxml()
    aj = ajustes if ajustes is not None else ajustes_iniciais(cfg, ambiente, d)
    cnpj = so_digitos(cfg["nfse_cnpj"])
    mun = cfg["nfse_municipio"]
    # 1 minuto para trás: a Sefin recusa DPS "do futuro" se o relógio do PC estiver adiantado
    agora_br = (agora_br or datetime.now(FUSO)) - timedelta(minutes=1)
    raiz = etree.Element(f"{{{NS}}}DPS", nsmap={None: NS}, versao=versao)
    inf = _sub(raiz, "infDPS")
    inf.set("Id", id_dps(mun, cnpj, serie, numero))
    _sub(inf, "tpAmb", "1" if ambiente == "producao" else "2")
    _sub(inf, "dhEmi", agora_br.strftime("%Y-%m-%dT%H:%M:%S-03:00"))
    _sub(inf, "verAplic", VER_APLIC)
    _sub(inf, "serie", str(int(serie)))
    _sub(inf, "nDPS", str(int(numero)))
    _sub(inf, "dCompet", d.competencia)
    _sub(inf, "tpEmit", "1")
    _sub(inf, "finNFSe", "0")
    _sub(inf, "cLocEmi", mun)

    prest = _sub(inf, "prest")
    _sub(prest, "CNPJ", cnpj)
    # IM só vai se a empresa tiver cadastro complementar (CNC) no município: E0116 (falta) x E0120 (sobra)
    im = inscricao_municipal(cfg)
    if im and aj["im"]:
        _sub(prest, "IM", im)
    # E0121/E0128: emitente prestador não manda nome nem endereço próprios (vêm do cadastro CNPJ)
    reg = _sub(prest, "regTrib")
    op = cfg.get("nfse_op_simples", "3")
    reg_esp = cfg.get("nfse_reg_especial", "0") or "0"
    _sub(reg, "opSimpNac", op)
    if op == "3":  # E0162/E0166: regApTribSN só (e sempre) para ME/EPP
        _sub(reg, "regApTribSN", cfg.get("nfse_reg_ap_sn", "1") or "1")
    _sub(reg, "regEspTrib", reg_esp)

    t = d.tomador
    doc = so_digitos(t.documento)
    if doc:
        toma = _sub(inf, "toma")
        _sub(toma, "CPF" if len(doc) == 11 else "CNPJ", doc)
        _sub(toma, "xNome", texto_xml(t.nome, 150))  # leiaute: até 150 (o XSD aceita 300)
        if t.informar_endereco:
            end = _sub(toma, "end")
            nac = _sub(end, "endNac")
            _sub(nac, "cMun", so_digitos(t.municipio))
            _sub(nac, "CEP", so_digitos(t.cep))
            _sub(end, "xLgr", texto_xml(t.logradouro, 255))
            _sub(end, "nro", texto_xml(t.numero or "S/N", 60))
            if t.complemento.strip():
                _sub(end, "xCpl", texto_xml(t.complemento, 156))
            _sub(end, "xBairro", texto_xml(t.bairro, 60))
        fone = so_digitos(t.telefone)
        if 6 <= len(fone) <= 20:
            _sub(toma, "fone", fone)
        emails = envio.emails_validos(t.email)
        if emails and len(emails[0]) <= 80:
            _sub(toma, "email", emails[0])

    if ind_dest:
        _sub(inf, "indDest", "0")  # 0 = o destinatário do serviço é o próprio tomador
    serv = _sub(inf, "serv")
    loc = _sub(serv, "locPrest")
    _sub(loc, "cLocPrestacao", mun)
    cs = _sub(serv, "cServ")
    _sub(cs, "cTribNac", so_digitos(cfg["nfse_ctribnac"]))
    ctm = codigo_trib_municipal(cfg)
    if ctm and op != "2":  # E0315: "000" não vale; E0313: MEI não informa
        _sub(cs, "cTribMun", ctm)
    nbs = so_digitos(cfg.get("nfse_nbs"))
    if nbs:
        _sub(cs, "cNBS", nbs)
    _sub(cs, "xDescServ", texto_xml(d.descricao, 2000))
    if d.info_complementar.strip():
        ic = _sub(serv, "infoCompl")
        _sub(ic, "xInfComp", texto_xml(d.info_complementar, 2000))

    val = _sub(inf, "valores")
    vsp = _sub(val, "vServPrest")
    _sub(vsp, "vServ", dec2(d.valor))
    # E1302/E1307: MEI ou regime especial não informam nada além do valor do serviço
    if op != "2" and reg_esp == "0":
        trib = _sub(val, "trib")
        tm = _sub(trib, "tribMun")
        _sub(tm, "tribISSQN", "1")
        _sub(tm, "tpRetISSQN", "2" if d.iss_retido else "1")
        aliq = _numero_cfg(cfg, "nfse_aliquota")
        if aliq and aj["aliq"]:
            _sub(tm, "pAliq", dec2(aliq))
        tot = _sub(trib, "totTrib")
        if op == "3":  # E0712: ME/EPP nunca usa indTotTrib; informa o % do Simples
            _sub(tot, "pTotTribSN", dec2(_numero_cfg(cfg, "nfse_trib_aprox_sn") or "0"))
        else:  # E0713: não optante não usa indTotTrib nem pTotTribSN
            pt = _sub(tot, "pTotTrib")
            for campo, chave in (
                ("pTotTribFed", "nfse_trib_aprox_fed"),
                ("pTotTribEst", "nfse_trib_aprox_est"),
                ("pTotTribMun", "nfse_trib_aprox_mun"),
            ):
                _sub(pt, campo, dec2(_numero_cfg(cfg, chave) or "0"))
    return etree.tostring(raiz, xml_declaration=True, encoding="UTF-8")


def _numero_cfg(cfg: dict, chave: str) -> str:
    return (cfg.get(chave) or "").replace(",", ".").strip()


def inscricao_municipal(cfg: dict) -> str:
    return re.sub(r"[^0-9A-Za-z]", "", cfg.get("nfse_im", ""))[:15]


def codigo_trib_municipal(cfg: dict) -> str:
    ctm = so_digitos(cfg.get("nfse_ctribmun"))
    ctm = ctm[-3:].zfill(3) if ctm else ""
    return "" if ctm == "000" else ctm


# Ajustes que dependem de cadastros do governo que o programa não consegue consultar antes. A Sefin diz pelo
# código do erro o que sobrou ou faltou; o programa corrige e reenvia a mesma DPS (recusada = não existe).
#   im   : mandar a inscrição municipal?   (E0120 sobra / E0116 falta)
#   aliq : mandar a alíquota do ISS?       (E0600/E0604/E0617/E0625/E0631/E0635 sobra; E0619/E0621/E0628/E0640 falta)
AJUSTES = {
    "E0120": ("im", False),
    "E0116": ("im", True),
    **{c: ("aliq", False) for c in ("E0600", "E0604", "E0617", "E0625", "E0631", "E0635")},
    **{c: ("aliq", True) for c in ("E0619", "E0621", "E0628", "E0640")},
}


def ajustes_iniciais(cfg: dict, ambiente: str, d: "DadosNota | None" = None) -> dict:
    """Ponto de partida: o que já deu certo antes (guardado na config) ou o caso mais comum."""
    retido = bool(d and d.iss_retido)
    salvo = cfg.get(f"nfse_ajustes_{ambiente}") or ""
    im = "im0" not in salvo
    # alíquota: no Simples ME/EPP só vai quando o ISS é retido (E0621 x E0625); fora do Simples o município
    # conveniado já sabe a alíquota (E0617). Se o município não estiver ativo, a Sefin pede e o programa manda.
    aliq = retido and cfg.get("nfse_op_simples", "3") == "3"
    if not retido and "aliq1" in salvo:
        aliq = True
    return {"im": im, "aliq": aliq}


def _codigos(erro: "ErroNFSe") -> list[str]:
    return [m.split(" - ")[0].split(":")[0].strip() for m in erro.detalhes]


def _proximo_ajuste(cfg: dict, aj: dict, erro: "ErroNFSe") -> dict | None:
    """Novo conjunto de ajustes que resolve a recusa, ou None se a recusa não é desse tipo."""
    novo = dict(aj)
    for cod in _codigos(erro):
        if cod not in AJUSTES:
            return None  # há outro problema na nota: não adianta reenviar
        campo, valor = AJUSTES[cod]
        if campo == "im" and valor and not inscricao_municipal(cfg):
            return None  # falta a IM e ela não foi preenchida
        if campo == "aliq" and valor and not _numero_cfg(cfg, "nfse_aliquota"):
            return None  # falta a alíquota e ela não foi preenchida
        novo[campo] = valor
    return novo if novo != aj else None


def montar_cancelamento(cfg: dict, chave: str, ambiente: str, codigo: str, motivo: str, versao: str = VERSAO) -> bytes:
    etree = _lxml()
    raiz = etree.Element(f"{{{NS}}}pedRegEvento", nsmap={None: NS}, versao=versao)
    inf = _sub(raiz, "infPedReg")
    inf.set("Id", f"PRE{chave}101101")
    _sub(inf, "tpAmb", "1" if ambiente == "producao" else "2")
    _sub(inf, "verAplic", VER_APLIC)
    _sub(inf, "dhEvento", (datetime.now(FUSO) - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%S-03:00"))
    _sub(inf, "CNPJAutor", so_digitos(cfg["nfse_cnpj"]))
    _sub(inf, "chNFSe", chave)
    ev = _sub(inf, "e101101")
    _sub(ev, "xDesc", "Cancelamento de NFS-e")
    _sub(ev, "cMotivo", codigo)
    _sub(ev, "xMotivo", texto_xml(motivo, 255))
    return etree.tostring(raiz, xml_declaration=True, encoding="UTF-8")


# ======================================================================== comunicação
def _gzip_b64(dados: bytes) -> str:
    return base64.b64encode(gzip.compress(dados)).decode("ascii")


def _de_gzip_b64(texto: str) -> bytes:
    bruto = base64.b64decode(texto)
    try:
        return gzip.decompress(bruto)
    except OSError:
        return bruto


def url_base(cfg: dict, ambiente: str) -> str:
    return (cfg.get(f"nfse_url_{ambiente}") or URLS[ambiente]).rstrip("/")


def _contexto_ssl(cert: Certificado) -> ssl.SSLContext:
    """Contexto HTTPS com o certificado do cliente (mTLS). A chave vai para um arquivo temporário cifrado com
    uma senha aleatória e é apagada logo depois de carregada."""
    from cryptography.hazmat.primitives import serialization

    ctx = ssl.create_default_context()
    # Python 3.13+ liga a verificação "estrita" (RFC 5280), que recusa algumas cadeias ICP-Brasil válidas.
    # A cadeia e o nome do servidor continuam sendo verificados normalmente.
    ctx.verify_flags &= ~getattr(ssl, "VERIFY_X509_STRICT", 0)
    senha = secrets.token_hex(16)
    pem = cert.chave.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.BestAvailableEncryption(senha.encode()),
    )
    pem += cert.cert.public_bytes(serialization.Encoding.PEM)
    for c in cert.cadeia:
        pem += c.public_bytes(serialization.Encoding.PEM)
    fd, nome = tempfile.mkstemp(suffix=".pem")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(pem)
        ctx.load_cert_chain(nome, password=senha)
    finally:
        try:
            os.remove(nome)
        except OSError:
            pass
    return ctx


@dataclass
class Resposta:
    status: int
    dados: dict
    texto: str


def _requisicao(cert: Certificado, metodo: str, url: str, corpo: dict | None = None, timeout=60) -> Resposta:
    if cert.thumb:
        try:
            status, texto = cert_windows.http(
                cert.thumb, metodo, url, json.dumps(corpo) if corpo is not None else None, timeout, VER_APLIC
            )
        except cert_windows.ErroCertWindows as e:
            raise ErroNFSe(
                "Não foi possível falar com o Sistema Nacional da NFS-e (internet, firewall ou o serviço "
                "do governo fora do ar). Tente de novo em alguns minutos.",
                [str(e)],
            ) from e
        return _resposta(status, texto)
    dados = json.dumps(corpo).encode("utf-8") if corpo is not None else None
    req = urllib.request.Request(
        url,
        data=dados,
        method=metodo,
        headers={"Content-Type": "application/json", "Accept": "application/json", "User-Agent": VER_APLIC},
    )
    try:
        with urllib.request.urlopen(req, context=_contexto_ssl(cert), timeout=timeout) as r:
            status, bruto = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, bruto = e.code, e.read()
    except (ssl.SSLCertVerificationError, urllib.error.URLError) as e:
        if not isinstance(getattr(e, "reason", e), ssl.SSLCertVerificationError):
            raise ErroNFSe(
                "Não foi possível falar com o Sistema Nacional da NFS-e (internet, firewall ou o "
                "serviço do governo fora do ar). Tente de novo em alguns minutos.",
                [str(getattr(e, "reason", e))],
            ) from e
        raise ErroNFSe(
            "O Windows não reconheceu o certificado de segurança do site do governo.\n"
            "Confira a data/hora do computador e rode o Windows Update.",
            [str(e)],
        ) from e
    except (TimeoutError, ConnectionError, ssl.SSLError, OSError) as e:
        motivo = getattr(e, "reason", e)
        raise ErroNFSe(
            "Não foi possível falar com o Sistema Nacional da NFS-e (internet, firewall ou o "
            "serviço do governo fora do ar). Tente de novo em alguns minutos.",
            [str(motivo)],
        ) from e
    return _resposta(status, bruto.decode("utf-8", "replace"))


def _resposta(status: int, texto: str) -> Resposta:
    try:
        j = json.loads(texto) if texto.strip() else {}
    except ValueError:
        j = {}
    return Resposta(status, j if isinstance(j, dict) else {"lista": j}, texto)


def _pegar(d: dict, *nomes):
    """d[nome] sem diferenciar maiúsculas/minúsculas."""
    if not isinstance(d, dict):
        return None
    minus = {str(k).lower(): v for k, v in d.items()}
    for n in nomes:
        if n.lower() in minus and minus[n.lower()] not in (None, ""):
            return minus[n.lower()]
    return None


def mensagens(dados: dict, chave="erro") -> list[str]:
    """Erros ('erro'/'erros') ou alertas ('alertas') da resposta, já formatados."""
    saida = []
    for k, v in (dados or {}).items():
        if not str(k).lower().startswith(chave):
            continue
        for item in v if isinstance(v, list) else [v]:
            if isinstance(item, dict):
                cod = _pegar(item, "codigo", "Codigo", "code") or ""
                desc = _pegar(item, "descricao", "mensagem", "message") or ""
                comp = _pegar(item, "complemento") or ""
                saida.append(" - ".join(str(x) for x in (cod, desc, comp) if x))
            elif item:
                saida.append(str(item))
    return saida


def _erro_resposta(r: Resposta, acao: str) -> ErroNFSe:
    msgs = mensagens(r.dados) or ([r.texto.strip()[:600]] if r.texto.strip() else [])
    if r.status in (401, 403) and not msgs:
        return ErroNFSe(
            f"O Sistema Nacional recusou o certificado ao {acao} (HTTP {r.status}). Confira se o "
            "certificado é o e-CNPJ da empresa e está dentro da validade."
        )
    codigo = msgs[0].split(" - ")[0] if msgs else ""
    texto = (
        f"A nota não foi aceita ao {acao}."
        if r.status < 500
        else f"O Sistema Nacional da NFS-e deu erro ao {acao} (HTTP {r.status}). Tente de novo em alguns minutos."
    )
    dica = DICAS.get(codigo)
    if dica:
        texto += "\n\n" + dica
    return ErroNFSe(texto, msgs or [f"HTTP {r.status}"], rejeitada=r.status < 500)


DICAS = {
    "E0014": "Já existe uma DPS com esse número. O programa vai usar o próximo número na próxima tentativa.",
    "E0010": "A série da DPS precisa ficar entre 1 e 49999 (Configurações > Nota fiscal).",
    "E0015": "A data de competência não pode ser depois de hoje.",
    "E0039": "A prefeitura do município da empresa ainda não usa o emissor nacional. Confirme com o contador.",
    "E0041": "No Simples, o município da empresa na nota precisa ser o mesmo do cadastro do CNPJ. Confira o "
    "código IBGE em Configurações > Nota fiscal.",
    "E0084": "O município da empresa na nota não confere com o cadastro do CNPJ. Confira o código IBGE em "
    "Configurações > Nota fiscal.",
    "E0116": "A prefeitura exige a inscrição municipal da empresa. Preencha em Configurações > Nota fiscal.",
    "E0119": "A inscrição municipal informada não está autorizada a emitir NFS-e. Confira o número com o contador.",
    "E0125": "A inscrição municipal está inativa na prefeitura. Confira com o contador.",
    "E0160": "A situação no Simples Nacional escolhida não bate com o cadastro da Receita. Confira em "
    "Configurações > Nota fiscal (o contador sabe qual é).",
    "E0175": 'No Simples com apuração pelo Simples o regime especial deve ser "Nenhum".',
    "E0178": 'O regime especial escolhido não é permitido pela prefeitura. Use "Nenhum" ou confirme com o contador.',
    "E0202": "O cliente da nota não pode ser a própria empresa.",
    "E0206": "CPF do cliente inválido.",
    "E0207": "Esse CPF não existe na Receita Federal. Confira o CPF do cliente.",
    "E0188": "CNPJ do cliente inválido.",
    "E0190": "Esse CNPJ não existe na Receita Federal. Confira o CNPJ do cliente.",
    "E0247": "E-mail do cliente inválido. Corrija ou apague o e-mail na tela de emissão.",
    "E0653": "O CEP do cliente não é do município informado. Use o botão Buscar CEP.",
    "E0655": 'A prefeitura não aceita ISS retido para esse cliente. Desmarque "ISS retido".',
    "E0310": "O código de tributação nacional não existe. Confira com o contador (Configurações > Nota fiscal).",
    "E0312": "A prefeitura não usa esse código de tributação nacional. Confira com o contador.",
    "E0314": "O código de tributação municipal não existe na prefeitura. Deixe em branco ou confira com o contador.",
    "E0316": "O código NBS não existe. Confira com o contador ou deixe em branco.",
    "E0595": "A alíquota do ISS não pode passar de 5%.",
    "E0621": "Com ISS retido a alíquota do ISS é obrigatória (mínimo 1,8%). Preencha em Configurações > Nota fiscal.",
    "E0619": "A prefeitura exige a alíquota do ISS. Preencha em Configurações > Nota fiscal.",
    "E0628": "Com ISS retido a alíquota do ISS é obrigatória (mínimo 1,8%). Preencha em Configurações > Nota fiscal.",
    "E0640": "A prefeitura exige a alíquota do ISS. Preencha em Configurações > Nota fiscal.",
    "E0855": "O governo passou a exigir os dados de IBS/CBS para esta empresa. Avise o suporte do programa.",
    "E0718": "A assinatura não confere com o CNPJ da empresa: use o certificado do mesmo CNPJ que está nas configurações.",
    "E1228": "O XML foi recusado por causa do formato. Avise o suporte do programa.",
    "E999": "Erro interno do sistema do governo. Costuma passar sozinho: tente de novo mais tarde.",
}


def emitir(banco: Banco, d: DadosNota) -> dict:
    """Envia a DPS e devolve a linha da tabela nfse já autorizada (com XML e PDF salvos).

    Roda fora da tela (pode ser chamada numa thread). Levanta ErroNFSe com mensagem amigável.
    """
    preparar_banco(banco)
    cfg = banco.config()
    problemas = validar(cfg, d)
    if problemas:
        raise ErroNFSe("Corrija antes de emitir:\n\n• " + "\n• ".join(problemas))
    ambiente = cfg.get("nfse_ambiente", "homologacao")
    cert = certificado_da_config(cfg)
    if cert.vencido:
        raise ErroNFSe(f"O certificado digital venceu em {cert.validade:%d/%m/%Y}. Renove-o e escolha o novo arquivo.")
    if cert.cnpj and cert.cnpj[:8] != so_digitos(cfg["nfse_cnpj"])[:8]:
        raise ErroNFSe(
            f"O certificado é do CNPJ {formatar_doc(cert.cnpj)}, mas a empresa configurada é "
            f"{formatar_doc(cfg['nfse_cnpj'])}."
        )
    if nota_ativa(banco, d.os_id, ambiente):
        raise ErroNFSe("Esta OS já tem uma nota fiscal autorizada. Cancele a nota antes de emitir outra.")

    # tentativa anterior que ficou sem resposta (queda de internet): ver se a Sefin chegou a gerar a nota
    for p in banco.con.execute(
        "SELECT * FROM nfse WHERE os_id=? AND situacao=? AND ambiente=?", (d.os_id, PENDENTE, ambiente)
    ).fetchall():
        recuperada = _recuperar_pendente(banco, cfg, cert, p)
        if recuperada:
            return recuperada

    serie = str(int(so_digitos(cfg.get("nfse_serie")) or "1"))
    numero = proximo_numero_dps(banco, ambiente, serie)
    ident = id_dps(cfg["nfse_municipio"], cfg["nfse_cnpj"], serie, numero)
    t = d.tomador
    cur = banco.con.execute(
        "INSERT INTO nfse(os_id, ambiente, serie, numero_dps, id_dps, situacao, valor, tomador, criada_em) "
        "VALUES(?,?,?,?,?,?,?,?,?)",
        (
            d.os_id,
            ambiente,
            serie,
            numero,
            ident,
            PENDENTE,
            float(d.valor),
            f"{t.nome} {formatar_doc(t.documento)}".strip() or "Consumidor não identificado",
            agora(),
        ),
    )
    nid = cur.lastrowid
    banco.con.commit()
    var = variante_leiaute(cfg, ambiente)
    outras = [x for x in VARIANTES if x != var]
    aj = ajustes_iniciais(cfg, ambiente, d)
    for _tentativa in range(12):
        versao, ind_dest = var
        xml = assinar(montar_dps(cfg, d, ambiente, serie, numero, versao=versao, ind_dest=ind_dest, ajustes=aj), cert)
        try:
            r = _requisicao(cert, "POST", url_base(cfg, ambiente) + "/nfse", {"dpsXmlGZipB64": _gzip_b64(xml)})
        except ErroNFSe as e:
            e.args = (
                e.args[0] + "\n\nSe a nota chegou a ser gerada, o programa recupera ela automaticamente na "
                "próxima tentativa de emissão desta OS.",
            )
            raise
        chave = _pegar(r.dados, "chaveAcesso")
        xml_nfse = _pegar(r.dados, "nfseXmlGZipB64")
        if r.status in (200, 201) and chave and xml_nfse:
            _guardar_versao(banco, ambiente, versao, ind_dest)
            _guardar_ajustes(banco, cfg, ambiente, aj, d)
            return _finalizar(banco, nid, chave, _de_gzip_b64(xml_nfse), d.os_id)
        erro = _erro_resposta(r, "emitir")
        if not erro.rejeitada:
            break
        if _versao_recusada(erro):  # essa variante do leiaute foi recusada: tenta a próxima
            if not outras:
                break
            var = outras.pop(0)
            continue
        novo = _proximo_ajuste(cfg, aj, erro)
        if novo is None:
            break
        aj = novo  # IM/alíquota sobrando ou faltando: corrige e reenvia
    if erro.rejeitada and not _versao_recusada(erro):
        _guardar_versao(banco, ambiente, versao, ind_dest)  # passou da checagem do leiaute: é a variante certa
        if not any(c in AJUSTES for c in _codigos(erro)):
            _guardar_ajustes(banco, cfg, ambiente, aj, d)
    if erro.rejeitada:
        # recusada: a DPS não existe na Sefin, então o número pode ser reaproveitado (exceto duplicidade)
        if any(m.startswith("E0014") for m in erro.detalhes):
            banco.con.execute("UPDATE nfse SET situacao='Rejeitada' WHERE id=?", (nid,))
        else:
            banco.con.execute("DELETE FROM nfse WHERE id=?", (nid,))
        banco.con.commit()
    raise erro


def _guardar_ajustes(banco: Banco, cfg: dict, ambiente: str, aj: dict, d: "DadosNota"):
    marcas = []
    if not aj["im"] and inscricao_municipal(cfg):
        marcas.append("im0")
    if aj["aliq"] and not d.iss_retido:
        marcas.append("aliq1")
    banco.salvar_config({f"nfse_ajustes_{ambiente}": ",".join(marcas)})


def _guardar_versao(banco: Banco, ambiente: str, versao: str, ind_dest: bool = False):
    banco.salvar_config({f"nfse_versao_{ambiente}": versao + ("|d" if ind_dest else "")})


def proximo_numero_dps(banco: Banco, ambiente: str, serie: str) -> int:
    r = banco.con.execute("SELECT MAX(numero_dps) FROM nfse WHERE ambiente=? AND serie=?", (ambiente, serie)).fetchone()
    inicial = int(so_digitos(banco.config().get(f"nfse_ndps_inicial_{ambiente}")) or 1)
    return max((r[0] or 0) + 1, inicial)


def _recuperar_pendente(banco, cfg, cert, p):
    base = url_base(cfg, p["ambiente"])
    try:
        r = _requisicao(cert, "GET", f"{base}/dps/{p['id_dps']}", timeout=30)
    except ErroNFSe:
        raise ErroNFSe(
            "Há uma tentativa de emissão anterior desta OS sem resposta e o Sistema Nacional não "
            "respondeu agora. Tente de novo em alguns minutos (para não gerar nota em dobro)."
        )
    chave = _pegar(r.dados, "chaveAcesso")
    if r.status == 200 and chave:
        r2 = _requisicao(cert, "GET", f"{base}/nfse/{chave}", timeout=30)
        xml_nfse = _pegar(r2.dados, "nfseXmlGZipB64")
        if r2.status == 200 and xml_nfse:
            return _finalizar(banco, p["id"], chave, _de_gzip_b64(xml_nfse), p["os_id"])
        raise ErroNFSe(
            "A nota de uma tentativa anterior foi gerada, mas não consegui baixar o XML agora. "
            "Tente de novo em alguns minutos."
        )
    if r.status == 404:
        banco.con.execute("DELETE FROM nfse WHERE id=?", (p["id"],))
        banco.con.commit()
        return None
    raise ErroNFSe(
        "Não foi possível conferir a tentativa de emissão anterior desta OS. Tente de novo em alguns minutos.",
        mensagens(r.dados) or [f"HTTP {r.status}"],
    )


def _finalizar(banco: Banco, nid, chave: str, xml_nfse: bytes, oid):
    info = ler_nfse(xml_nfse)
    numero = info.get("nNFSe") or ""
    nome = f"NFSe_{numero or chave[-10:]}" + (f"_OS{numero_os(oid)}" if oid else "")
    if info.get("tpAmb") == "2":
        nome += "_homologacao"
    arq_xml = pasta_notas() / f"{nome}.xml"
    if arq_xml.exists():
        arq_xml = pasta_notas() / f"{nome}_{chave[-8:]}.xml"
    arq_xml.write_bytes(xml_nfse)
    banco.con.execute(
        "UPDATE nfse SET situacao=?, chave=?, numero=?, emitida_em=?, arquivo_xml=? WHERE id=?",
        (AUTORIZADA, chave, numero, agora(), arq_xml.name, nid),
    )
    if oid:
        amb = " (homologação, sem valor fiscal)" if info.get("tpAmb") == "2" else ""
        banco._registrar_historico(oid, banco.obter_os(oid)["status"], f"NFS-e nº {numero} emitida{amb}")
    banco.con.commit()
    nota = obter_nota(banco, nid)
    try:
        gerar_pdf(banco, nota)
    except Exception:  # noqa: BLE001 - o PDF pode ser gerado depois
        pass
    return obter_nota(banco, nid)


def cancelar(banco: Banco, nid, codigo: str, motivo: str):
    preparar_banco(banco)
    cfg = banco.config()
    nota = obter_nota(banco, nid)
    if not nota or nota["situacao"] != AUTORIZADA:
        raise ErroNFSe("Esta nota não está autorizada; não há o que cancelar.")
    motivo = texto_xml(motivo, 255)
    if len(motivo) < 15:
        raise ErroNFSe("Escreva o motivo do cancelamento com pelo menos 15 letras.")
    cert = certificado_da_config(cfg)
    xml = assinar(
        montar_cancelamento(
            cfg, nota["chave"], nota["ambiente"], codigo, motivo, versao_leiaute(cfg, nota["ambiente"])
        ),
        cert,
    )
    r = _requisicao(
        cert,
        "POST",
        f"{url_base(cfg, nota['ambiente'])}/nfse/{nota['chave']}/eventos",
        {"pedidoRegistroEventoXmlGZipB64": _gzip_b64(xml)},
    )
    if r.status not in (200, 201) or mensagens(r.dados):
        raise _erro_resposta(r, "cancelar")
    ev = _pegar(r.dados, "eventoXmlGZipB64")
    if ev and nota["arquivo_xml"]:
        (pasta_notas() / nota["arquivo_xml"]).with_name(
            Path(nota["arquivo_xml"]).stem + "_cancelamento.xml"
        ).write_bytes(_de_gzip_b64(ev))
    banco.con.execute(
        "UPDATE nfse SET situacao=?, cancelada_em=?, motivo_cancelamento=? WHERE id=?",
        (CANCELADA, agora(), f"{MOTIVOS_CANCELAMENTO.get(codigo, '')}: {motivo}", nid),
    )
    if nota["os_id"] and banco.obter_os(nota["os_id"]):
        banco._registrar_historico(
            nota["os_id"], banco.obter_os(nota["os_id"])["status"], f"NFS-e nº {nota['numero']} cancelada ({motivo})"
        )
    banco.con.commit()
    nota = obter_nota(banco, nid)
    try:
        gerar_pdf(banco, nota)
    except Exception:  # noqa: BLE001
        pass
    return nota


def testar_conexao(cfg: dict, ambiente: str | None = None) -> str:
    """Abre o certificado e faz uma consulta inofensiva na Sefin. Devolve um texto de sucesso."""
    ambiente = ambiente or cfg.get("nfse_ambiente", "homologacao")
    cert = certificado_da_config(cfg)
    ident = id_dps(
        cfg.get("nfse_municipio") or "0000000", cfg.get("nfse_cnpj") or cert.cnpj or "0", "1", 999999999999999
    )
    r = _requisicao(cert, "GET", f"{url_base(cfg, ambiente)}/dps/{ident}", timeout=30)
    if r.status in (401, 403, 495, 496):
        raise _erro_resposta(r, "testar a conexão")
    if r.status >= 500:
        raise ErroNFSe(
            f"O Sistema Nacional respondeu com erro (HTTP {r.status}). Pode estar fora do ar; tente mais tarde.",
            mensagens(r.dados),
        )
    return (
        f"Conexão com o Sistema Nacional ({AMBIENTES[ambiente].split(' (')[0]}) funcionando.\n\n"
        f"Certificado: {cert.titular}\nCNPJ: {formatar_doc(cert.cnpj) or '—'}\n"
        f"Válido até: {cert.validade:%d/%m/%Y}"
    )


# ======================================================================== leitura do XML da NFS-e
def ler_nfse(xml: bytes) -> dict:
    """Campos usados no DANFSe. Chaves = nome da tag (o primeiro encontrado), com alguns caminhos explícitos."""
    from xml.etree import ElementTree as ET

    raiz = ET.fromstring(xml)
    n = f"{{{NS}}}"

    def acha(el, caminho):
        if el is None:
            return None
        return el.find("/".join(n + p for p in caminho.split("/")))

    def txt(el, caminho, padrao=""):
        e = acha(el, caminho)
        return (e.text or "").strip() if e is not None and e.text else padrao

    inf = raiz.find(f".//{n}infNFSe")
    dps = raiz.find(f".//{n}infDPS")
    if inf is None:
        raise ErroNFSe("XML da NFS-e inválido.")
    emit = acha(inf, "emit")
    toma = acha(dps, "toma")
    val = acha(inf, "valores")
    d = {
        "Id": inf.get("Id", ""),
        "chave": inf.get("Id", "")[3:],
        "nNFSe": txt(inf, "nNFSe"),
        "xLocEmi": txt(inf, "xLocEmi"),
        "xLocPrestacao": txt(inf, "xLocPrestacao"),
        "xLocIncid": txt(inf, "xLocIncid"),
        "xTribNac": txt(inf, "xTribNac"),
        "xTribMun": txt(inf, "xTribMun"),
        "xNBS": txt(inf, "xNBS"),
        "dhProc": txt(inf, "dhProc"),
        "cStat": txt(inf, "cStat"),
        "ambGer": txt(inf, "ambGer"),
        "emit_doc": txt(emit, "CNPJ") or txt(emit, "CPF"),
        "emit_im": txt(emit, "IM"),
        "emit_nome": txt(emit, "xNome"),
        "emit_fant": txt(emit, "xFant"),
        "emit_lgr": txt(emit, "enderNac/xLgr"),
        "emit_nro": txt(emit, "enderNac/nro"),
        "emit_cpl": txt(emit, "enderNac/xCpl"),
        "emit_bairro": txt(emit, "enderNac/xBairro"),
        "emit_mun": txt(emit, "enderNac/cMun"),
        "emit_uf": txt(emit, "enderNac/UF"),
        "emit_cep": txt(emit, "enderNac/CEP"),
        "emit_fone": txt(emit, "fone"),
        "emit_email": txt(emit, "email"),
        "vBC": txt(val, "vBC"),
        "pAliqAplic": txt(val, "pAliqAplic"),
        "vISSQN": txt(val, "vISSQN"),
        "vTotalRet": txt(val, "vTotalRet"),
        "vLiq": txt(val, "vLiq"),
        "tpAmb": txt(dps, "tpAmb"),
        "dhEmi": txt(dps, "dhEmi"),
        "serie": txt(dps, "serie"),
        "nDPS": txt(dps, "nDPS"),
        "dCompet": txt(dps, "dCompet"),
        "opSimpNac": txt(dps, "prest/regTrib/opSimpNac"),
        "regApTribSN": txt(dps, "prest/regTrib/regApTribSN"),
        "regEspTrib": txt(dps, "prest/regTrib/regEspTrib"),
        "toma_doc": txt(toma, "CNPJ") or txt(toma, "CPF"),
        "toma_nome": txt(toma, "xNome"),
        "toma_im": txt(toma, "IM"),
        "toma_fone": txt(toma, "fone"),
        "toma_email": txt(toma, "email"),
        "toma_lgr": txt(toma, "end/xLgr"),
        "toma_nro": txt(toma, "end/nro"),
        "toma_cpl": txt(toma, "end/xCpl"),
        "toma_bairro": txt(toma, "end/xBairro"),
        "toma_mun": txt(toma, "end/endNac/cMun"),
        "toma_cep": txt(toma, "end/endNac/CEP"),
        "cTribNac": txt(dps, "serv/cServ/cTribNac"),
        "cTribMun": txt(dps, "serv/cServ/cTribMun"),
        "cNBS": txt(dps, "serv/cServ/cNBS"),
        "xDescServ": txt(dps, "serv/cServ/xDescServ"),
        "cLocPrestacao": txt(dps, "serv/locPrest/cLocPrestacao"),
        "xInfComp": txt(dps, "serv/infoCompl/xInfComp"),
        "vServ": txt(dps, "valores/vServPrest/vServ"),
        "vDescIncond": txt(dps, "valores/vDescCondIncond/vDescIncond"),
        "vDescCond": txt(dps, "valores/vDescCondIncond/vDescCond"),
        "tribISSQN": txt(dps, "valores/trib/tribMun/tribISSQN"),
        "tpRetISSQN": txt(dps, "valores/trib/tribMun/tpRetISSQN"),
        "pTotTribSN": txt(dps, "valores/trib/totTrib/pTotTribSN"),
        "vRetIRRF": txt(dps, "valores/trib/tribFed/vRetIRRF"),
        "vRetCP": txt(dps, "valores/trib/tribFed/vRetCP"),
        "vRetCSLL": txt(dps, "valores/trib/tribFed/vRetCSLL"),
    }
    return d


def gerar_pdf(banco: Banco, nota) -> Path:
    from .pdf_nfse import gerar_danfse

    if not nota["arquivo_xml"]:
        raise ErroNFSe("Esta nota não tem XML salvo.")
    arq_xml = pasta_notas() / nota["arquivo_xml"]
    if not arq_xml.exists():
        raise ErroNFSe(f"O XML da nota não foi encontrado:\n{arq_xml}")
    destino = arq_xml.with_suffix(".pdf")
    gerar_danfse(
        ler_nfse(arq_xml.read_bytes()),
        destino,
        cancelada=nota["situacao"] == CANCELADA,
        logo=paths.logo_empresa(banco.config().get("loja_logo", "")),
    )
    if nota["arquivo_pdf"] != destino.name:
        banco.con.execute("UPDATE nfse SET arquivo_pdf=? WHERE id=?", (destino.name, nota["id"]))
        banco.con.commit()
    return destino


def caminho_pdf(banco: Banco, nota) -> Path:
    """PDF da nota (gera de novo se o arquivo sumiu)."""
    if nota["arquivo_pdf"]:
        p = pasta_notas() / nota["arquivo_pdf"]
        if p.exists():
            return p
    return gerar_pdf(banco, nota)


# ======================================================================== textos para enviar ao cliente
ASSUNTO_NFSE = "Nota fiscal de serviço nº {numero} - {loja}"
EMAIL_NFSE = (
    "Olá, {cliente}!\n\n"
    "Segue em anexo a nota fiscal de serviço (NFS-e) nº {numero}, referente à OS {os} ({equipamento}).\n"
    "Valor: {valor}.\n\n"
    "A autenticidade pode ser conferida em https://www.nfse.gov.br/ConsultaPublica com a chave:\n{chave}\n\n"
    "Atenciosamente,\n{loja}\n{loja_telefone}"
)
WHATS_NFSE = (
    "Olá, {cliente}! Aqui é da *{loja}*.\n\n"
    "Segue a *nota fiscal de serviço nº {numero}* referente à OS {os} ({equipamento}), "
    "no valor de *{valor}*.\n\n"
    "Vou enviar o PDF logo abaixo."
)


def dados_texto_nota(banco: Banco, nota) -> dict:
    dados = envio.dados_texto(banco, nota["os_id"]) if nota["os_id"] else envio._Dic()
    dados.update(numero=nota["numero"] or "", chave=nota["chave"] or "", valor=envio._moeda(nota["valor"]))
    return dados
