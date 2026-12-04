"""Ensaio óptico-acústico sintético, sem abrir microfone ou alto-falantes."""
import json
from pathlib import Path
import tempfile
import unittest
import wave

from prepare_voice import MODELS, model_root
from voice import model_path, voice_token


class SpeechModels(unittest.TestCase):
    @unittest.skipUnless(all((model_root()/MODELS[k]).is_dir() for k in ("pt","en")),
                         "Modelos locais de voz ainda não instalados")
    def test_wake_and_bilingual_recognition(self):
        import vosk
        import win32com.client
        vosk.SetLogLevel(-1)
        phrases = [("en","Jarvis","jarvis",True),
                   ("pt","Verificar o estado do computador.","computador",False),
                   ("en","Check the computer.","computer",False)]
        with tempfile.TemporaryDirectory() as folder:
            for index,(lang,phrase,keyword,wake) in enumerate(phrases):
                with self.subTest(idioma=lang,frase=phrase):
                    sapi = win32com.client.Dispatch("SAPI.SpVoice")
                    voice_token(sapi,lang)
                    expected = "416" if lang == "pt" else "409"
                    if expected not in sapi.Voice.GetAttribute("Language").lower().split(";"):
                        self.skipTest(f"Sem voz de síntese instalada para {lang}")
                    path = Path(folder)/f"{index}.wav"
                    output = win32com.client.Dispatch("SAPI.SpFileStream")
                    output.Format.Type = 18  # SAFT16kHz16BitMono
                    output.Open(str(path),3,False)
                    sapi.AudioOutputStream = output
                    try:
                        sapi.Speak(phrase,16)
                    finally:
                        output.Close()
                    model = vosk.Model(model_path(lang))
                    with wave.open(str(path)) as audio:
                        options = ['["jarvis", "hey jarvis", "[unk]"]'] if wake else []
                        decoder = vosk.KaldiRecognizer(model,audio.getframerate(),*options)
                        data = audio.readframes(audio.getnframes())
                    decoder.AcceptWaveform(data)
                    words = json.loads(decoder.FinalResult())["text"].split()
                    self.assertIn(keyword,words)
