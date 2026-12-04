"""Microfone e fala locais. Os modelos só são carregados durante a escuta."""
from array import array
from collections import deque
import json
import math
from pathlib import Path
import queue
import threading
import time
import winreg

from PySide6.QtCore import QObject, Signal
from prepare_voice import MODELS, model_root


def model_path(key):
    path = model_root() / MODELS[key]
    if not path.is_dir():
        raise FileNotFoundError(f"Instale o modelo de voz com prepare_voice.py {key}.")
    return str(path)


def voice_token(sapi, lang):
    import win32com.client
    code = "416" if lang == "pt" else "409"
    candidates = list(sapi.GetVoices())
    base = r"SOFTWARE\Microsoft\Speech_OneCore\Voices\Tokens"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base) as key:
            for i in range(winreg.QueryInfoKey(key)[0]):
                token = win32com.client.Dispatch("SAPI.SpObjectToken")
                token.SetId("HKEY_LOCAL_MACHINE\\" + base + "\\" + winreg.EnumKey(key, i))
                candidates.append(token)
    except OSError:
        pass
    def rank(token):
        return (code in token.GetAttribute("Language").lower().split(";"),
                token.GetAttribute("Gender").lower() == "male")
    for token in sorted(candidates, key=rank, reverse=True):
        if rank(token)[0]:
            try:
                sapi.Voice = token
                return token.GetDescription()
            except Exception:
                continue
    return sapi.Voice.GetDescription()


def speaker_match(stored, current):
    if len(stored) != len(current) or not current:
        return False
    norm = math.hypot(*stored) * math.hypot(*current)
    return bool(norm and sum(a*b for a,b in zip(stored, current)) / norm >= 0.55)


def profile_file():
    return model_root() / "speaker.dpapi"


class Voice(QObject):
    level = Signal(float)
    command = Signal(str)
    state = Signal(str)
    error = Signal(str)
    ended = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.session = None
        self.speech = threading.Event()
        self.enroll = threading.Event()
        self.running = False

    def silence(self):
        self.speech.set()

    def say(self, text, lang):
        self.silence()
        stop = threading.Event()
        self.speech = stop
        def run():
            import pythoncom
            import win32com.client
            pythoncom.CoInitialize()
            try:
                sapi = win32com.client.Dispatch("SAPI.SpVoice")
                voice_token(sapi, lang)
                if not stop.is_set():
                    sapi.Speak(text[:10000], 1 | 16)  # async, always plain text
                    while not sapi.WaitUntilDone(60):
                        if stop.is_set():
                            sapi.Speak("", 1 | 2)
                            break
            except Exception as exc:
                self.error.emit(str(exc))
            finally:
                pythoncom.CoUninitialize()
        threading.Thread(target=run, daemon=True).start()

    def stop(self):
        self.silence()
        if self.session:
            self.session.set()
        self.enroll.clear()

    def start(self, lang, sensitivity, noise_gate, identify):
        if self.running:
            return
        self.running = True
        stop = threading.Event()
        self.session = stop
        def run():
            try:
                self.listen(stop, lang, sensitivity, noise_gate, identify)
            except Exception as exc:
                if not stop.is_set():
                    self.error.emit(str(exc))
            finally:
                self.running = False
                self.ended.emit()
        threading.Thread(target=run, daemon=True).start()

    def listen(self, stop, lang, sensitivity, noise_gate, identify):
        import sounddevice as sd
        import vosk
        import win32crypt
        vosk.SetLogLevel(-1)
        en = vosk.Model(model_path("en"))
        wake = vosk.KaldiRecognizer(en, 16000, '["jarvis", "hey jarvis", "[unk]"]')
        model = en if lang == "en" else vosk.Model(model_path(lang))
        recog = vosk.KaldiRecognizer(model, 16000)
        template = None
        if identify:
            recog.SetSpkModel(vosk.SpkModel(model_path("speaker")))
            if profile_file().exists():
                template = json.loads(win32crypt.CryptUnprotectData(profile_file().read_bytes(), None, None, None, 0)[1])
        chunks = queue.Queue(maxsize=30)
        def callback(data, frames, timing, status):
            try:
                chunks.put_nowait(bytes(data))
            except queue.Full:
                pass
        with sd.RawInputStream(samplerate=16000, blocksize=1600, channels=1, dtype="int16", callback=callback):
            deadline = 0
            self.state.emit("Diga “Jarvis” e aguarde o sinal na tela.")
            while not stop.is_set():
                try:
                    chunk = chunks.get(timeout=.15)
                except queue.Empty:
                    continue
                samples = array("h", chunk)
                rms = math.sqrt(sum(v*v for v in samples) / max(1, len(samples)))
                self.level.emit(min(1., rms / 3000))
                if noise_gate and rms < 25 + (100 - sensitivity) * 2:
                    chunk = bytes(len(chunk))
                if not deadline:
                    complete = wake.AcceptWaveform(chunk)
                    estimate = json.loads(wake.Result() if complete else wake.PartialResult())
                    if "jarvis" in estimate.get("text", estimate.get("partial", "")).split():
                        self.silence()
                        recog.Reset()
                        wake.Reset()
                        deadline = time.monotonic() + 15
                        self.state.emit("Ouvindo comando…")
                    continue
                if recog.AcceptWaveform(chunk):
                    result = json.loads(recog.Result())
                    words = result.get("text", "").strip()
                    if words:
                        vector = result.get("spk", [])
                        if identify and self.enroll.is_set():
                            if vector:
                                profile_file().write_bytes(win32crypt.CryptProtectData(json.dumps(vector).encode(), "Perfil vocal", None, None, None, 0))
                                template = vector
                                self.enroll.clear()
                                self.state.emit("Perfil vocal salvo. Diga “Jarvis”.")
                            else:
                                self.state.emit("Amostra curta. Diga “Jarvis” e leia uma frase mais longa.")
                        elif identify and not speaker_match(template or [], vector):
                            self.state.emit("Voz não identificada. Diga “Jarvis” para repetir.")
                        elif not stop.is_set():
                            self.command.emit(words)
                            self.state.emit("Aguardando “Jarvis”.")
                        deadline = 0
                if deadline and time.monotonic() >= deadline:
                    deadline = 0
                    self.state.emit("Aguardando “Jarvis”.")
