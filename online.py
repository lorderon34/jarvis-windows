"""Consultas públicas e integração com a instalação oficial do Codex."""
import http.client
import ipaddress
import os
import shutil
import socket
import ssl
import subprocess
import tempfile
import urllib.parse
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path


class PageText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hidden = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript", "template"}:
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript", "template"}:
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, data):
        if not self.hidden and data.strip():
            self.parts.append(data.strip())


def public_get(url):
    for hop in range(5):
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme != "https" or not parsed.hostname or parsed.port not in (None,443) or parsed.username is not None or parsed.password is not None:
            raise ValueError("Use um endereço HTTPS público sem credenciais.")
        host = parsed.hostname.encode("idna").decode()
        addresses = socket.getaddrinfo(host,443,type=socket.SOCK_STREAM)
        if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global or ipaddress.ip_address(a[4][0]).is_multicast for a in addresses):
            raise ValueError("A leitura é restrita a endereços públicos.")
        conn = http.client.HTTPSConnection(host,timeout=12)
        # Connect to a checked address and verify the certificate against the hostname.
        with socket.create_connection((addresses[0][4][0],443),timeout=12) as raw:
            conn.sock = ssl.create_default_context().wrap_socket(raw,server_hostname=host)
            try:
                path = urllib.parse.quote(parsed.path or "/",safe="/%:@!$&'()*+,;=-._~")
                conn.request("GET",path+("?" + parsed.query if parsed.query else ""),headers={"User-Agent":"JarvisDesktop/1.0","Accept-Encoding":"identity"})
                res = conn.getresponse()
                if res.status in (301,302,303,307,308) and res.getheader("Location"):
                    url = urllib.parse.urljoin(url,res.getheader("Location"))
                    continue
                if res.status != 200:
                    raise RuntimeError(f"O site respondeu HTTP {res.status}.")
                content = res.read(2_000_001)
                if len(content)>2_000_000:
                    raise ValueError("Página maior que 2 MB.")
                return url,res.headers.get_content_type(),res.headers.get_content_charset() or "utf-8",content
            finally:
                conn.close()
    raise ValueError("O site excedeu o limite de redirecionamentos.")


def read_page(url):
    source,mime,encoding,body = public_get(url)
    if mime not in {"text/html","application/xhtml+xml","text/plain"}:
        raise ValueError("Selecione uma página HTML ou texto.")
    page = body.decode(encoding,errors="replace")
    if mime != "text/plain":
        parser = PageText()
        parser.feed(page)
        page = " ".join(parser.parts)
    return source+"\n\n"+" ".join(page.split())[:12000]


def search(query, language="pt"):
    if not query.strip() or len(query)>500:
        raise ValueError("Use de 1 a 500 caracteres para a pesquisa.")
    params = urllib.parse.urlencode({"q":query,"format":"rss","setlang":language})
    _,_,_,body = public_get("https://www.bing.com/search?"+params)
    hits = []
    for item in ET.fromstring(body).findall("./channel/item"):
        link = item.findtext("link","")
        if urllib.parse.urlsplit(link).scheme not in ("http","https"):
            continue
        parser = PageText()
        parser.feed(item.findtext("description",""))
        hits.append({"title":item.findtext("title","")[:250],"url":link,"summary":" ".join(parser.parts)[:900]})
    return hits[:5]


def codex_executable():
    binary = shutil.which("codex.exe")
    if not binary:
        # Start Menu launches may have a different PATH from a developer shell.
        ps = Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
        query = "(Get-AppxPackage -Name OpenAI.Codex | Select-Object -First 1).InstallLocation"
        result = subprocess.run([ps,"-NoProfile","-NonInteractive","-Command",query],capture_output=True,text=True,timeout=8,creationflags=subprocess.CREATE_NO_WINDOW)
        if result.stdout.strip():
            candidate = Path(result.stdout.strip())/"app/resources/codex.exe"
            if candidate.is_file():
                binary = str(candidate)
    if not binary:
        raise RuntimeError("Instale o Codex para Windows e entre na sua conta.")
    return binary


def ask_codex(question):
    executable = codex_executable()
    with tempfile.TemporaryDirectory(prefix="jarvis-consulta-") as folder:
        output = Path(folder)/"resposta.txt"
        args = [executable,"--search","-a","never","exec","--ignore-user-config","--ephemeral",
                "--skip-git-repo-check","--sandbox","read-only","--disable","shell_tool",
                "--disable","unified_exec","--disable","apps","--disable","plugins","-C",folder,"-o",str(output),"-"]
        proc = subprocess.run(args,input=question,text=True,encoding="utf-8",errors="replace",
                              cwd=folder,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,
                              creationflags=subprocess.CREATE_NO_WINDOW)
        if proc.returncode or not output.is_file():
            raise RuntimeError("O Codex não concluiu a consulta. Confira o login e os limites da conta no aplicativo Codex.")
        return output.read_text(encoding="utf-8").strip()


def open_project(folder):
    project = Path(folder).resolve(strict=True)
    if not project.is_dir():
        raise ValueError("Selecione uma pasta de projeto.")
    subprocess.Popen([codex_executable(),"app",str(project)],creationflags=subprocess.CREATE_NO_WINDOW,
                     stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
