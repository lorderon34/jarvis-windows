"""Catálogo de operações locais e telemetria do Windows."""
import itertools
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import zipfile
from datetime import datetime
from pathlib import Path, PureWindowsPath

import psutil
import pythoncom
import win32com.client
from win32com.shell import shell, shellcon


def documents():
    return Path(shell.SHGetFolderPath(0, shellcon.CSIDL_PERSONAL, None, 0))


def data_dir():
    return Path(os.environ["LOCALAPPDATA"]) / "JARVIS"


def safe_path(text):
    root = documents().resolve(strict=True)
    rel = PureWindowsPath(text.strip() or ".")
    if rel.anchor or any(p in ("..",) or ":" in p or
                         p.endswith((" ", ".")) or PureWindowsPath(p).is_reserved() or
                         any(c in p for c in '*?<>|"') for p in rel.parts):
        raise ValueError("Use um caminho relativo, dentro de Documentos.")
    target = root
    for part in rel.parts:
        target /= part
        if os.path.lexists(target):
            reject_link(target)
    return target


def reject_link(path):
    attrs = path.lstat().st_file_attributes
    if attrs & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError("Links, junções e pontos de reanálise requerem seleção de um arquivo físico.")


def list_files(arg):
    path = safe_path(arg)
    with os.scandir(path) as entries:
        names = sorted(x.name for x in itertools.islice(entries, 201))
    return "\n".join(names[:200]) + ("\n[lista limitada a 200]" if len(names) > 200 else "") or "Pasta vazia."


def create_folder(arg):
    path = safe_path(arg)
    path.mkdir(parents=False, exist_ok=False)
    return "Pasta criada: " + str(path)


def backup(arg):
    if not arg.strip() or not PureWindowsPath(arg.strip()).parts:
        raise ValueError("Selecione uma subpasta ou um arquivo em Documentos.")
    source = safe_path(arg)
    dest = data_dir() / "Backups"
    dest.mkdir(parents=True, exist_ok=True)
    if dest.resolve().is_relative_to(source):
        raise ValueError("A origem contém o destino do backup.")
    # An incomplete archive never receives its final filename.
    fd, pending = tempfile.mkstemp(prefix="criando-", suffix=".partial", dir=dest)
    os.close(fd)
    output = dest / (time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:12] + ".zip")
    total = count = 0
    def entries(path):
        reject_link(path)
        yield path
        if path.is_dir():
            for child in path.iterdir():
                yield from entries(child)
    try:
        with zipfile.ZipFile(pending, "w", compression=zipfile.ZIP_STORED) as archive:
            for path in entries(source):
                size = path.stat().st_size if path.is_file() else 0
                count += 1
                total += size
                if count > 10000 or total > 512 * 1024 ** 2:
                    raise ValueError("Selecione até 10 mil itens e 512 MiB por backup.")
                archive.write(path, path.relative_to(source.parent))
        with zipfile.ZipFile(pending) as archive:
            if archive.testzip() is not None:
                raise IOError("Falha na verificação do backup.")
        os.replace(pending, output)
    finally:
        Path(pending).unlink(missing_ok=True)
    return f"Backup verificado ({count} itens): {output}"


def open_app(arg):
    system = Path(os.environ["SystemRoot"])
    apps = {"calculadora": system / "System32/calc.exe", "bloco de notas": system / "System32/notepad.exe",
            "explorador": system / "explorer.exe"}
    key = arg.strip().casefold()
    if key == "configurações":
        os.startfile("ms-settings:")
    elif key in apps:
        subprocess.Popen([str(apps[key])], cwd=system)
    else:
        raise ValueError("Selecione calculadora, bloco de notas, explorador ou configurações.")
    return f"Solicitação de abertura enviada para {key}."


def volume(arg):
    from pycaw.pycaw import AudioUtilities
    value = int(arg.strip())
    if not 0 <= value <= 100:
        raise ValueError("O volume deve estar entre 0 e 100.")
    pythoncom.CoInitialize()
    try:
        endpoint = AudioUtilities.GetSpeakers().EndpointVolume
        endpoint.SetMasterVolumeLevelScalar(value / 100, None)
        return f"Volume verificado: {round(endpoint.GetMasterVolumeLevelScalar() * 100)}%"
    finally:
        pythoncom.CoUninitialize()


def _wmi(namespace):
    return win32com.client.Dispatch("WbemScripting.SWbemLocator").ConnectServer(".", namespace.replace("/", chr(92)))


def _sensors():
    cache = {"gpu": None, "temp": None, "temp_source": None}
    pythoncom.CoInitialize()
    try:
        try:
            # Sum all processes sharing each physical GPU engine, report busiest engine.
            engines = {}
            for row in _wmi("root/cimv2").ExecQuery(
                    "SELECT Name,UtilizationPercentage FROM Win32_PerfFormattedData_GPUPerformanceCounters_GPUEngine"):
                _, sep, engine = str(row.Name).partition("_luid_")
                if sep:
                    engines[engine] = engines.get(engine, 0) + int(row.UtilizationPercentage)
            if engines:
                cache["gpu"] = min(100, max(engines.values()))
                del row
        except Exception:
            pass
        try:
            temps = [float(row.Value) for row in _wmi("root/LibreHardwareMonitor").ExecQuery(
                "SELECT Name,Value FROM Sensor WHERE SensorType='Temperature'") if
                any(marker in str(row.Name).lower() for marker in ("cpu package", "cpu core", "tctl", "tdie"))]
            if temps:
                cache.update(temp=max(temps), temp_source="CPU · LibreHardwareMonitor")
        except Exception:
            pass
        if cache["temp"] is None:
            try:
                from amd_sensor import edge_temperature
                value = edge_temperature()
                if value is not None:
                    cache.update(temp=value, temp_source="GPU · AMD ADL (borda)")
            except (AttributeError, OSError):
                pass
    finally:
        pythoncom.CoUninitialize()
        with _sensor_lock:
            _cached.update(cache)
            _cached["busy"] = False


_sensor_lock = threading.Lock()
_cached = {"gpu": None, "temp": None, "temp_source": None, "last": float("-inf"), "busy": False}
_cpu_last = psutil.cpu_times()
_cpu_percent = None


def status():
    global _cpu_last, _cpu_percent
    with _sensor_lock:
        now = time.monotonic()
        if not _cached["busy"] and now - _cached["last"] >= 10:
            _cached.update(last=now, busy=True)
            threading.Thread(target=_sensors, daemon=True).start()
        result = {k: _cached[k] for k in ("gpu", "temp", "temp_source")}
        ticks = psutil.cpu_times()
        busy = ticks.user + ticks.system - _cpu_last.user - _cpu_last.system
        elapsed = busy + ticks.idle - _cpu_last.idle
        if elapsed > 0:
            _cpu_percent = round(max(0, min(100, 100 * busy / elapsed)), 1)
            _cpu_last = ticks
        result["cpu"] = _cpu_percent
    result.update(ram=psutil.virtual_memory().percent,
                  disk=psutil.disk_usage(Path(os.environ["SystemRoot"]).anchor).percent)
    return result


def diagnostics(arg=""):
    memory = psutil.virtual_memory()
    free = psutil.disk_usage(Path(os.environ["SystemRoot"]).anchor).free
    lines = [f"Processadores lógicos: {psutil.cpu_count()}",
             f"CPU em uso (amostra de 0,3 s): {psutil.cpu_percent(0.3):.0f}%",
             f"RAM disponível: {memory.available / 2**30:.1f} de {memory.total / 2**30:.1f} GiB",
             f"Espaço livre no volume do sistema: {free / 2**30:.1f} GiB"]
    pythoncom.CoInitialize()
    try:
        lines += ["Adaptador de vídeo: " + str(row.Name) for row in
                  _wmi("root/cimv2").ExecQuery("SELECT Name FROM Win32_VideoController")]
    finally:
        pythoncom.CoUninitialize()
    if memory.available < 2 * 2**30 or free < 10 * 2**30:
        lines.append("Recomendação: verifique os maiores consumidores de memória e espaço.")
    return "\n".join(lines)


def security(arg=""):
    pythoncom.CoInitialize()
    try:
        rows = list(_wmi("root/Microsoft/Windows/Defender").ExecQuery(
            "SELECT AntivirusEnabled,RealTimeProtectionEnabled,AntivirusSignatureLastUpdated FROM MSFT_MpComputerStatus"))
        if not rows:
            return "Microsoft Defender não disponibilizou o estado do antivírus."
        row = rows[0]
        show = lambda x: "ativo" if x is True or x == -1 else ("inativo" if x is False or x == 0 else "indisponível")
        stamp = str(row.AntivirusSignatureLastUpdated or "indisponível")
        if stamp.endswith("+000") and stamp[:14].isdigit():
            stamp = datetime.strptime(stamp[:14], "%Y%m%d%H%M%S").strftime("%d/%m/%Y %H:%M UTC")
        result = (f"Microsoft Defender: {show(row.AntivirusEnabled)}\n"
                  f"Proteção em tempo real: {show(row.RealTimeProtectionEnabled)}\n"
                  f"Assinaturas atualizadas em: {stamp}")
        del row, rows
        return result
    finally:
        pythoncom.CoUninitialize()


def set_autostart(enable):
    import winreg
    keyname = r"Software\Microsoft\Windows\CurrentVersion\Run"
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, keyname) as key:
        if enable:
            launcher = data_dir() / "Iniciar.cmd"
            app = Path(__file__).resolve().with_name("main.py")
            # Use a stable launcher for installed releases so autostart follows updates.
            if launcher.is_file() and app.is_relative_to(data_dir() / "releases"):
                command = f'"{os.environ["ComSpec"]}" /d /c ""{launcher}""'
            else:
                command = subprocess.list2cmdline([str(Path(sys.executable).with_name("pythonw.exe")), str(app)])
            winreg.SetValueEx(key, "JARVIS", 0, winreg.REG_SZ, command)
        else:
            try:
                winreg.DeleteValue(key, "JARVIS")
            except FileNotFoundError:
                pass


ACTIONS = {"diagnostics": diagnostics, "security": security, "list_files": list_files, "backup": backup,
           "open_app": open_app, "create_folder": create_folder, "volume": volume}
