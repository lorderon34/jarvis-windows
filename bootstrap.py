"""Instalador por usuário; os lançadores permanecem estáveis entre versões."""
import argparse
import contextlib
from datetime import datetime
import json
import msvcrt
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import uuid

from runtime import get_executable, online, start_service

ROOT = Path(os.environ["LOCALAPPDATA"]) / "JARVIS"
SOURCE = Path(__file__).resolve().parent
ID_PATTERN = r"[0-9]{8}-[0-9]{6}-[0-9a-f]{8}"


@contextlib.contextmanager
def install_lock(root):
    root.mkdir(parents=True, exist_ok=True)
    with (root / "install.lock").open("a+b") as handle:
        handle.seek(0)
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise RuntimeError("Outra instalação está em andamento.") from exc
        try:
            yield
        finally:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


def read_state(root):
    path = root / "versions.json"
    state = json.loads(path.read_text(encoding="ascii")) if path.exists() else {}
    for value in state.values():
        if value is not None and not re.fullmatch(ID_PATTERN, value):
            raise ValueError("Registro de versões inválido.")
    return state


def write_state(root, current, previous):
    path = root / "versions.json"
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps({"current":current,"previous":previous}), encoding="ascii")
    os.replace(temp, path)


def setup_models(exe, release):
    errors = []
    voice = subprocess.run([exe, release / "prepare_voice.py", "pt", "en", "speaker"])
    if voice.returncode:
        errors.append("voz")
    try:
        if not online() and not get_executable():
            subprocess.run(["winget.exe","install","--id","Ollama.Ollama","--exact","--source","winget",
                            "--accept-source-agreements","--accept-package-agreements"], check=True)
        if not start_service(wait=True):
            raise RuntimeError("Ollama indisponível em 127.0.0.1:11434.")
        subprocess.run([exe, release / "intelligence.py", "prepare", "--data-dir", ROOT / "data"], check=True)
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(exc)
        errors.append("linguagem/visão")
    if errors:
        raise RuntimeError("Preparação pendente (" + ", ".join(errors) + "). Execute Modelos.cmd para retomar.")


def install(root, skip_models, no_shortcut):
    if sys.version_info[:2] != (3,12) or struct.calcsize("P") != 8:
        raise RuntimeError("Instale Python 3.12 x64.")
    with install_lock(root):
        state = read_state(root)
        version = datetime.now().strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:8]
        release = root / "releases" / version
        release.mkdir(parents=True)
        for path in SOURCE.iterdir():
            if path.is_file() and path.suffix.lower() in (".py",".txt",".md",".cmd",".cs",".ico",".png"):
                shutil.copy2(path, release / path.name)
        shutil.copytree(SOURCE / "tests", release / "tests", ignore=shutil.ignore_patterns("__pycache__"))
        envdir = release / ".venv"
        subprocess.run([sys.executable, "-m", "venv", envdir], check=True)
        exe = envdir / "Scripts" / "python.exe"
        subprocess.run([exe, "-m","pip","install","--disable-pip-version-check","-r",release / "requirements.txt"],check=True)
        test_env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
        subprocess.run([exe,"-m","unittest","discover","-s","tests"], cwd=release, env=test_env, check=True)
        subprocess.run([exe,"-c","import ui, core, voice, windows_tools"], cwd=release, env=test_env, check=True)
        for name in ("Iniciar.cmd","bootstrap.py","runtime.py","Modelos.cmd","Reverter.cmd","python312.cmd"):
            shutil.copy2(release / name, root / name)
        compiler = Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
        launcher = root / "Iniciar.cmd"
        if compiler.is_file():
            subprocess.run([compiler,"/nologo","/target:winexe","/codepage:65001","/reference:System.Web.Extensions.dll",
                            "/reference:System.Windows.Forms.dll","/win32icon:"+str(release/"jarvis.ico"),
                            "/out:"+str(release/"JARVIS.exe"),release/"Launcher.cs"],check=True)
            candidate = root / "JARVIS.new.exe"
            shutil.copy2(release/"JARVIS.exe",candidate)
            launcher = root / "JARVIS.exe"
            os.replace(candidate,launcher)
        shutil.copy2(release/"jarvis.ico",root/"jarvis.ico")
        write_state(root, version, state.get("current"))
        if not no_shortcut:
            subprocess.run([exe,"-c",(
                "import sys,win32com.client; from win32com.shell import shell,shellcon; from pathlib import Path; "
                "d=Path(shell.SHGetFolderPath(0,shellcon.CSIDL_PROGRAMS,None,0)); "
                "s=win32com.client.Dispatch('WScript.Shell').CreateShortcut(str(d/'J.A.R.V.I.S.lnk')); "
                "s.TargetPath=sys.argv[1]; s.IconLocation=sys.argv[2]+',0'; s.WorkingDirectory=str(Path(sys.argv[1]).parent); s.Save(); "
                "from windows_identity import identify_shortcut; identify_shortcut(d/'J.A.R.V.I.S.lnk')"),launcher,root / "jarvis.ico"],cwd=release,check=True)
        print("Aplicativo instalado em",root,flush=True)
        if not skip_models:
            setup_models(exe, release)


def dispatch(args):
    root = Path(args.root).resolve()
    if args.command == "install":
        return install(root,args.skip_models,args.no_shortcut)
    if args.command == "rollback":
        with install_lock(root):
            state = read_state(root)
            old = state.get("previous")
            if not old or not (root / "releases" / old / ".venv/Scripts/python.exe").is_file():
                raise RuntimeError("Não há versão anterior íntegra para restaurar.")
            write_state(root,old,state["current"])
            print("Versão selecionada:",old)
        return
    current = read_state(root).get("current")
    if not current:
        raise RuntimeError("Execute Instalar.cmd antes de continuar.")
    release = root / "releases" / current
    exe = release / ".venv/Scripts/python.exe"
    if args.command == "models":
        setup_models(exe,release)
    elif args.command == "start":
        subprocess.Popen([exe.with_name("pythonw.exe"),release / "main.py"],cwd=release)
    else:
        subprocess.run([exe,release / "maintenance.py","check"],cwd=release,check=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("command", choices=("install","start","rollback","models","check"))
    cli.add_argument("--root",default=ROOT,help="Pasta de instalação das versões do software.")
    cli.add_argument("--skip-models",action="store_true")
    cli.add_argument("--no-shortcut",action="store_true")
    try:
        dispatch(cli.parse_args())
    except (OSError,ValueError,RuntimeError,subprocess.CalledProcessError) as error:
        sys.exit(str(error))
