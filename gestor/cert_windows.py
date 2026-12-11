"""Certificado digital instalado no Windows (o mesmo que o Chrome/Opera usam), sem precisar exportar o .pfx.

Funciona mesmo quando a chave privada foi instalada como "não exportável": quem assina e quem abre a conexão
segura é o próprio Windows (.NET, via PowerShell, que vem em todo Windows). O Python só manda os dados a assinar
e recebe a assinatura de volta; a chave nunca sai do cofre do Windows.
"""

import base64
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPT = r"""
param([string]$Entrada, [string]$Saida)
$ErrorActionPreference = 'Stop'
$r = @{}
function Abrir-Cert([string]$t) {
    foreach ($loc in 'CurrentUser', 'LocalMachine') {
        $st = New-Object System.Security.Cryptography.X509Certificates.X509Store('My', $loc)
        $st.Open('ReadOnly')
        $c = $null
        foreach ($x in $st.Certificates) { if ($x.Thumbprint -eq $t) { $c = $x } }
        $st.Close()
        if ($c) { return $c }
    }
    throw "CERT_NAO_ENCONTRADO"
}
try {
    $e = [IO.File]::ReadAllText($Entrada, [Text.Encoding]::UTF8) | ConvertFrom-Json
    if ($e.acao -eq 'listar') {
        $lista = @()
        foreach ($loc in 'CurrentUser', 'LocalMachine') {
            try {
                $st = New-Object System.Security.Cryptography.X509Certificates.X509Store('My', $loc)
                $st.Open('ReadOnly')
                foreach ($c in $st.Certificates) {
                    if ($c.HasPrivateKey) {
                        $lista += @{ thumb = $c.Thumbprint; der = [Convert]::ToBase64String($c.RawData); local = $loc }
                    }
                }
                $st.Close()
            } catch { }
        }
        $r.certs = $lista
    }
    elseif ($e.acao -eq 'assinar') {
        $c = Abrir-Cert $e.thumb
        $k = [System.Security.Cryptography.X509Certificates.RSACertificateExtensions]::GetRSAPrivateKey($c)
        if (-not $k) { throw "SEM_CHAVE" }
        $dados = [Convert]::FromBase64String($e.dados)
        try {
            $sig = $k.SignData($dados, [System.Security.Cryptography.HashAlgorithmName]::SHA256,
                               [System.Security.Cryptography.RSASignaturePadding]::Pkcs1)
        } catch {
            # chave num provedor antigo (CSP "Enhanced Cryptographic Provider") não faz SHA-256:
            # reabre a mesma chave pelo provedor "RSA and AES", que faz.
            if (-not ($k -is [System.Security.Cryptography.RSACryptoServiceProvider])) { throw }
            $ki = $k.CspKeyContainerInfo
            $p = New-Object System.Security.Cryptography.CspParameters(24, 'Microsoft Enhanced RSA and AES Cryptographic Provider', $ki.KeyContainerName)
            $p.KeyNumber = [int]$ki.KeyNumber
            $p.Flags = [System.Security.Cryptography.CspProviderFlags]::UseExistingKey
            if ($ki.MachineKeyStore) { $p.Flags = $p.Flags -bor [System.Security.Cryptography.CspProviderFlags]::UseMachineKeyStore }
            $k2 = New-Object System.Security.Cryptography.RSACryptoServiceProvider($p)
            $sig = $k2.SignData($dados, 'SHA256')
        }
        $r.assinatura = [Convert]::ToBase64String($sig)
    }
    elseif ($e.acao -eq 'http') {
        try {
            [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 -bor [Net.SecurityProtocolType]'Tls13'
        } catch {
            [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        }
        $c = Abrir-Cert $e.thumb
        $req = [System.Net.HttpWebRequest]::Create([string]$e.url)
        $req.Method = [string]$e.metodo
        $req.Accept = 'application/json'
        $req.UserAgent = [string]$e.agente
        $req.Timeout = [int]$e.timeout * 1000
        $req.ReadWriteTimeout = [int]$e.timeout * 1000
        [void]$req.ClientCertificates.Add($c)
        if ($e.corpo) {
            $b = [Text.Encoding]::UTF8.GetBytes([string]$e.corpo)
            $req.ContentType = 'application/json'
            $req.ContentLength = $b.Length
            $s = $req.GetRequestStream(); $s.Write($b, 0, $b.Length); $s.Close()
        }
        $resp = $null
        try { $resp = $req.GetResponse() }
        catch {
            $ex = $_.Exception
            while ($ex -and -not ($ex -is [System.Net.WebException])) { $ex = $ex.InnerException }
            if ($ex -and $ex.Response) { $resp = $ex.Response } else { throw }
        }
        $r.status = [int]$resp.StatusCode
        $sr = New-Object IO.StreamReader($resp.GetResponseStream(), [Text.Encoding]::UTF8)
        $r.corpo = $sr.ReadToEnd()
        $resp.Close()
    }
} catch {
    $ex = $_.Exception
    $msgs = @()
    while ($ex) { $msgs += $ex.Message; $ex = $ex.InnerException }
    $r.erro = ($msgs -join ' | ')
}
[IO.File]::WriteAllText($Saida, ($r | ConvertTo-Json -Depth 6 -Compress), (New-Object Text.UTF8Encoding($false)))
"""


class ErroCertWindows(Exception):
    pass


def disponivel() -> bool:
    return sys.platform == "win32" or bool(os.environ.get("GESTOR_POWERSHELL"))


def _powershell() -> str:
    if os.environ.get("GESTOR_POWERSHELL"):
        return os.environ["GESTOR_POWERSHELL"]
    raiz = os.environ.get("SystemRoot", r"C:\Windows")
    exe = Path(raiz) / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    return str(exe) if exe.exists() else "powershell.exe"


def _executar(entrada: dict, timeout=120) -> dict:
    if not disponivel():
        raise ErroCertWindows("Certificado do Windows só funciona no Windows.")
    with tempfile.TemporaryDirectory(prefix="gestor_cert_") as pasta:
        script = Path(pasta) / "cert.ps1"
        arq_ent = Path(pasta) / "entrada.json"
        arq_sai = Path(pasta) / "saida.json"
        script.write_text(SCRIPT, encoding="utf-8-sig")
        arq_ent.write_text(json.dumps(entrada), encoding="utf-8")
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            proc = subprocess.run(
                [
                    _powershell(),
                    "-NoProfile",
                    "-NonInteractive",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(script),
                    "-Entrada",
                    str(arq_ent),
                    "-Saida",
                    str(arq_sai),
                ],
                capture_output=True,
                timeout=timeout,
                creationflags=flags,
            )
        except FileNotFoundError as e:
            raise ErroCertWindows(
                "Não encontrei o PowerShell do Windows, necessário para usar o certificado "
                "instalado. Use o arquivo .pfx."
            ) from e
        except subprocess.TimeoutExpired as e:
            raise ErroCertWindows("O Windows demorou demais para responder (certificado / conexão).") from e
        if not arq_sai.exists():
            detalhe = (proc.stderr or proc.stdout or b"").decode("utf-8", "replace").strip()[:500]
            raise ErroCertWindows(f"O PowerShell não conseguiu usar o certificado.\n\n{detalhe}")
        return json.loads(arq_sai.read_text(encoding="utf-8-sig") or "{}")


def _erro(r: dict):
    erro = r.get("erro")
    if not erro:
        return
    if "CERT_NAO_ENCONTRADO" in erro:
        raise ErroCertWindows(
            "O certificado escolhido não está mais instalado no Windows (foi renovado ou "
            "removido?). Escolha de novo em Configurações > Nota fiscal."
        )
    if "SEM_CHAVE" in erro or "Keyset does not exist" in erro or "Conjunto de chaves" in erro:
        raise ErroCertWindows("O Windows não liberou a chave privada deste certificado para o programa.")
    raise ErroCertWindows(erro)


def listar() -> list[dict]:
    """Certificados com chave privada instalados no Windows: [{thumb, der(bytes), local}]."""
    r = _executar({"acao": "listar"}, timeout=60)
    _erro(r)
    certs = r.get("certs") or []
    if isinstance(certs, dict):
        certs = [certs]
    vistos, saida = set(), []
    for c in certs:
        if c.get("thumb") and c["thumb"] not in vistos:
            vistos.add(c["thumb"])
            saida.append({"thumb": c["thumb"], "der": base64.b64decode(c.get("der") or ""), "local": c.get("local")})
    return saida


def obter_der(thumb: str) -> bytes:
    for c in listar():
        if c["thumb"].upper() == (thumb or "").upper():
            return c["der"]
    raise ErroCertWindows(
        "O certificado escolhido não está mais instalado no Windows (foi renovado ou "
        "removido?). Escolha de novo em Configurações > Nota fiscal."
    )


def assinar(thumb: str, dados: bytes) -> bytes:
    """Assinatura RSA PKCS#1 v1.5 com SHA-256, feita pelo Windows."""
    r = _executar({"acao": "assinar", "thumb": thumb, "dados": base64.b64encode(dados).decode()})
    _erro(r)
    return base64.b64decode(r["assinatura"])


def http(thumb: str, metodo: str, url: str, corpo: str | None, timeout: int, agente: str) -> tuple[int, str]:
    """Requisição HTTPS com o certificado do Windows (mTLS). Devolve (status, texto). Erro de rede: exceção."""
    r = _executar(
        {
            "acao": "http",
            "thumb": thumb,
            "metodo": metodo,
            "url": url,
            "corpo": corpo or "",
            "timeout": timeout,
            "agente": agente,
        },
        timeout=timeout + 60,
    )
    _erro(r)
    return int(r.get("status") or 0), r.get("corpo") or ""
