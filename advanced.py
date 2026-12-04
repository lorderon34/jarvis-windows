"""Interactive Windows operations. Only an explicit desktop confirmation dispatches them."""
import ctypes
import ipaddress
import json
import os
import re
import shutil
import subprocess
import urllib.parse
import http.client
from pathlib import Path

import win32api
import win32con
import win32gui
from win32com.shell import shell, shellcon

LABELS = {
    "copy_file": ("Copiar arquivo", "Caminho de origem | caminho de destino (novo)"),
    "trash_file": ("Mover arquivo para a Lixeira", "Caminho completo do arquivo"),
    "close_window": ("Solicitar fechamento de janela", "Título completo da janela"),
    "keyboard_text": ("Copiar texto para a área de transferência", "Texto a disponibilizar para colagem"),
    "window_key": ("Enviar tecla a uma janela", "Título completo | tecla (F5, Home, End, PageUp ou PageDown)"),
    "window_controls": ("Inspecionar controles de janela", "Título completo de uma janela visível"),
    "diagnostic_script": ("Criar script de diagnóstico", "Caminho de destino novo (.ps1 ou .cmd)"),
    "diagnostic_command": ("Executar diagnóstico por shell", "powershell para processos ou cmd para a versão do Windows"),
    "mouse_move": ("Posicionar ponteiro", "Coordenadas X,Y"),
    "monitor_mode": ("Configurar monitores", "interno, externo, duplicar ou estender"),
    "install_package": ("Instalar pelo WinGet", "ID exato do pacote no catálogo winget"),
    "update_package": ("Atualizar pelo WinGet", "ID exato do pacote no catálogo winget"),
    "terminal_ps": ("Abrir PowerShell interativo", "Diretório de trabalho (opcional)"),
    "terminal_cmd": ("Abrir CMD interativo", "Diretório de trabalho (opcional)"),
    "open_game": ("Iniciar jogo do Steam", "ID numérico do jogo instalado"),
    "light": ("Controlar iluminação via Home Assistant", "light.entidade ligada ou light.entidade desligada"),
}


def folder(text):
    root = Path(text or Path.home()).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Selecione uma pasta.")
    return str(root)


def local_url(address):
    url = urllib.parse.urlsplit(address)
    ip = ipaddress.ip_address(url.hostname or "")
    if url.scheme not in {"http","https"} or not (ip.is_loopback or ip.is_private) or ip.is_link_local or ip.is_unspecified or ip.is_multicast or url.username or url.password or url.path not in {"","/"} or url.query or url.fragment:
        raise ValueError("Use um endereço IP local do seu Home Assistant.")
    return url


def run(kind, arg, settings):
    system = Path(os.environ["SystemRoot"]) / "System32"
    if kind == "diagnostic_script":
        path = Path(arg)
        scripts = {".ps1":"Get-Process | Sort-Object CPU -Descending | Select-Object -First 10 Name,Id,CPU", ".cmd":"@echo off\nver\ntasklist"}
        body = scripts.get(path.suffix.casefold())
        if not body:
            raise ValueError("Escolha .ps1 ou .cmd.")
        with path.open("x",encoding="ascii") as handle:
            handle.write(body+"\n")
        return f"Script criado em {path}."
    if kind == "diagnostic_command":
        commands = {"powershell":[str(system/"WindowsPowerShell/v1.0/powershell.exe"),"-NoProfile","-NonInteractive","-Command","Get-Process | Sort-Object CPU -Descending | Select-Object -First 10 Name,Id,CPU | Out-String"],
                    "cmd":[str(system/"cmd.exe"),"/d","/c","ver"]}
        if arg not in commands:
            raise ValueError("Selecione powershell ou cmd.")
        return subprocess.check_output(commands[arg],timeout=15,creationflags=subprocess.CREATE_NO_WINDOW).decode(errors="replace").strip()
    if kind == "window_controls":
        hwnd = win32gui.FindWindow(None,arg)
        if not arg or not hwnd or not win32gui.IsWindowVisible(hwnd):
            raise ValueError("Janela visível não encontrada.")
        from pywinauto import Desktop
        items = Desktop(backend="uia").window(handle=hwnd).descendants(depth=4)
        return "\n".join(f"{c.element_info.control_type} · {c.window_text()[:100]}" for c in items[:100]) or "Nenhum controle público."
    if kind == "window_key":
        title, _, key = arg.partition("|")
        keys = {"f5":win32con.VK_F5,"home":win32con.VK_HOME,"end":win32con.VK_END,"pageup":win32con.VK_PRIOR,"pagedown":win32con.VK_NEXT}
        hwnd = win32gui.FindWindow(None,title.strip())
        if not title.strip() or not hwnd or not win32gui.IsWindowVisible(hwnd) or key.strip().lower() not in keys:
            raise ValueError("Janela ou tecla inválida.")
        vk = keys[key.strip().lower()]
        win32gui.PostMessage(hwnd,win32con.WM_KEYDOWN,vk,1)
        win32gui.PostMessage(hwnd,win32con.WM_KEYUP,vk,0xC0000001)
        return "Tecla enviada à fila de eventos da janela."
    if kind == "copy_file":
        a, sep, b = arg.partition("|")
        if not sep:
            raise ValueError("Separe origem e destino com |.")
        with Path(a.strip()).open("rb") as src, Path(b.strip()).open("xb") as dst:
            try:
                shutil.copyfileobj(src, dst)
            except OSError:
                dst.close()
                Path(b.strip()).unlink(missing_ok=True)
                raise
        return "Cópia concluída."
    if kind == "trash_file":
        path = Path(arg).resolve(strict=True)
        if not path.is_file() or str(path).startswith("\\\\"):
            raise ValueError("Selecione um arquivo local.")
        code, aborted = shell.SHFileOperation((0,shellcon.FO_DELETE,str(path),None,shellcon.FOF_ALLOWUNDO | shellcon.FOF_NOCONFIRMATION,None,None))
        if code or aborted:
            raise OSError("O Windows não concluiu a operação.")
        return "Operação de Lixeira concluída pelo Windows."
    if kind == "close_window":
        hwnd = win32gui.FindWindow(None, arg)
        if not hwnd or not arg or not win32gui.IsWindowVisible(hwnd):
            raise ValueError("Janela visível não encontrada.")
        win32gui.PostMessage(hwnd, win32con.WM_CLOSE, 0, 0)
        return "Fechamento solicitado. Verifique eventuais avisos para salvar."
    if kind == "keyboard_text":
        import win32clipboard
        win32clipboard.OpenClipboard()
        try:
            win32clipboard.EmptyClipboard()
            win32clipboard.SetClipboardText(arg, win32con.CF_UNICODETEXT)
        finally:
            win32clipboard.CloseClipboard()
        return "Texto copiado."
    if kind == "mouse_move":
        x,y = map(int,arg.split(","))
        win32api.SetCursorPos((x,y))
        return f"Ponteiro em {win32api.GetCursorPos()}."
    if kind == "monitor_mode":
        modes = {"interno":"/internal", "externo":"/external", "estender":"/extend", "duplicar":"/clone"}
        command = [str(Path(os.environ["SystemRoot"])/"System32"/"DisplaySwitch.exe"), modes[arg.casefold()]]
    elif kind in {"install_package","update_package"}:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{1,120}", arg):
            raise ValueError("ID de pacote inválido.")
        command = ["winget","install" if kind=="install_package" else "upgrade","--id",arg,"--exact","--source","winget","--disable-interactivity"]
    elif kind in {"terminal_ps","terminal_cmd"}:
        system = Path(os.environ["SystemRoot"]) / "System32"
        program = system / ("WindowsPowerShell/v1.0/powershell.exe" if kind=="terminal_ps" else "cmd.exe")
        subprocess.Popen([str(program)],cwd=folder(arg),creationflags=subprocess.CREATE_NEW_CONSOLE)
        return "Terminal aberto para entrada manual."
    elif kind == "open_game":
        if not re.fullmatch(r"\d{1,12}",arg):
            raise ValueError("Use o ID numérico do Steam.")
        os.startfile(f"steam://rungameid/{arg}")
        return "Solicitação enviada ao Steam."
    elif kind == "light":
        entity, state = arg.split()
        if not re.fullmatch(r"light\.[a-z0-9_]{1,128}",entity) or state not in {"ligada","desligada"}:
            raise ValueError("Entidade ou estado inválido.")
        address = local_url(settings["ha_url"])
        cls = http.client.HTTPSConnection if address.scheme=="https" else http.client.HTTPConnection
        if cls is http.client.HTTPConnection and not ipaddress.ip_address(address.hostname).is_loopback:
            raise ValueError("Use HTTPS para proteger o token na rede local.")
        conn = cls(address.hostname,address.port,timeout=10)
        try:
            service = "turn_on" if state=="ligada" else "turn_off"
            conn.request("POST","/api/services/light/"+service,json.dumps({"entity_id":entity}),
                         {"Content-Type":"application/json","Authorization":"Bearer "+settings["ha_token"]})
            response = conn.getresponse()
            if response.status != 200:
                raise RuntimeError(f"Home Assistant retornou HTTP {response.status}.")
            return "Serviço de iluminação aceito pelo Home Assistant."
        finally:
            conn.close()
    else:
        raise ValueError("Ferramenta desconhecida.")
    result = subprocess.run(command,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,timeout=300,creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode:
        raise RuntimeError(result.stdout.decode(errors="replace")[-800:] or f"Código {result.returncode}")
    return "Comando concluído."

