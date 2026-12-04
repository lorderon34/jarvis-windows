"""Bootstrap do serviço Ollama no endereço local padrão."""
import os
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

HOST = "http://127.0.0.1:11434"


def online():
    local = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with local.open(HOST + "/api/version", timeout=1) as response:
            return response.status == 200
    except OSError:
        return False


def get_executable():
    path = Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Ollama" / "ollama.exe"
    return str(path) if path.is_file() else shutil.which("ollama.exe")


def start_service(wait=False):
    if online():
        return True
    exe = get_executable()
    if not exe:
        return False
    env = {**os.environ, "OLLAMA_HOST": "127.0.0.1:11434", "OLLAMA_VULKAN": "1", "OLLAMA_NO_CLOUD": "1"}
    subprocess.Popen([exe, "serve"], env=env, cwd=str(Path(exe).parent), stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
    if wait:
        for _ in range(40):
            if online():
                return True
            time.sleep(.5)
        return False
    return True
