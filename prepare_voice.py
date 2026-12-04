"""Baixa os modelos Vosk oficiais e publica cada instalação atomicamente."""
import argparse
import os
from pathlib import Path
import shutil
import tempfile
import urllib.request
import zipfile

MODELS = {
    "pt": "vosk-model-small-pt-0.3",
    "en": "vosk-model-small-en-us-0.15",
    "speaker": "vosk-model-spk-0.4",
}


def model_root():
    return Path(os.environ.get("JARVIS_VOICE_DIR") or Path(os.environ["LOCALAPPDATA"]) / "JARVIS" / "voice")


def install(language):
    name = MODELS[language]
    root = model_root()
    root.mkdir(parents=True, exist_ok=True)
    dest = root / name
    if dest.is_dir():
        return dest
    with tempfile.TemporaryDirectory(dir=root) as temp:
        work = Path(temp)
        archive = work / "download.zip"
        with urllib.request.urlopen(f"https://alphacephei.com/vosk/models/{name}.zip", timeout=120) as stream, archive.open("wb") as out:
            shutil.copyfileobj(stream, out)
        with zipfile.ZipFile(archive) as z:
            for member in z.infolist():
                path = (work / member.filename).resolve()
                if not path.is_relative_to(work / name):
                    raise ValueError("O modelo contém um caminho inesperado.")
            z.extractall(work)
        try:
            (work / name).rename(dest)
        except FileExistsError:
            if not dest.is_dir():
                raise
    return dest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("languages", nargs="*", default=["pt", "en"])
    for lang in parser.parse_args().languages:
        print(install(lang))
