"""Coordinator for the desktop client, encrypted memory and durable local tasks."""
import contextlib
import io
import json
import math
import os
import re
import subprocess
import sys
import threading
import time
import win32api
import win32job
from datetime import datetime
import ctypes
from pathlib import Path

from intelligence import AGENTS, Intelligence
from storage import Store, protect, reveal
import windows_tools
from advanced import LABELS

QUEUED = {"reminder", "diagnostics", "security", "backup", "list_files", "research", "web"}
INTERACTIVE = {"open_app", "create_folder", "volume"} | set(LABELS)
DEFAULT_PERMISSIONS = dict.fromkeys(QUEUED | INTERACTIVE | {"chat", "screen", "webcam", "file_vision", "microphone", "codex"}, False)
DEFAULT_PERMISSIONS.update(chat=True, reminder=True, diagnostics=True)
DEFAULT_SETTINGS = {"mode": "balanced", "max_seconds": 120, "retries": 2, "respect_games": True}
FINAL = {"done", "failed", "cancelled", "review"}


def checked(value, limit=12000):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError(f"Informe um texto de 1 a {limit} caracteres.")
    return value.strip()


def fullscreen_session():
    state = ctypes.c_int()
    code = ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state))
    return code == 0 and state.value in (3,4)


class Core:
    def __init__(self, directory=None, start_worker=True):
        self.directory = Path(directory or Path(os.environ["LOCALAPPDATA"]) / "JARVIS" / "data")
        self.store = Store(self.directory)
        self.brain = Intelligence(self.directory)
        self.lock = threading.RLock()
        self.dialog = threading.Lock()
        self.closed = threading.Event()
        self.wake = threading.Event()
        self.generation = 0
        self.last_warning = {}
        self.processes = {}
        self._recover()
        self.worker = threading.Thread(target=self._loop, daemon=True)
        if start_worker:
            self.worker.start()

    def _recover(self):
        for row in self.store.rows("SELECT id,kind FROM jobs WHERE state='running'"):
            state = "review" if row["kind"] == "backup" else "pending"
            self.store.write("UPDATE jobs SET state=? WHERE id=?", (state, row["id"]))
            self._log(f"Recuperação da tarefa {row['id']} · {state}")

    def _log(self, message):
        self.store.write("INSERT INTO events(at,body) VALUES(?,?)", (time.time(), protect(str(message))))

    def history(self):
        return [f"{datetime.fromtimestamp(r['at']):%d/%m %H:%M}  {reveal(r['body'])}"
                for r in self.store.rows("SELECT * FROM events ORDER BY id DESC LIMIT 200")]

    def settings(self):
        return {**DEFAULT_SETTINGS, **self.store.get("settings", {}), "paused": self.store.get("paused", False)}

    def configure(self, key, value):
        if key == "paused":
            return self.stop() if value else self.resume()
        if key == "mode" and value not in {"eco", "performance", "balanced"}:
            raise ValueError("Modo desconhecido.")
        if key in {"max_seconds", "retries"}:
            low, high = (2, 900) if key == "max_seconds" else (0, 5)
            if type(value) is not int or not low <= value <= high:
                raise ValueError(f"Use um inteiro entre {low} e {high}.")
        with self.lock:
            settings = self.store.get("settings", {})
            settings[key] = value
            self.store.set("settings", settings)

    def permissions(self):
        return {**DEFAULT_PERMISSIONS, **self.store.get("permissions", {})}

    def _check(self, kind):
        if self.closed.is_set() or self.store.get("paused", False):
            raise PermissionError("O assistente está pausado.")
        if not self.permissions().get(kind, False):
            raise PermissionError(f"Autorize o recurso {kind} em Permissões.")

    def _kill(self, predicate):
        for token, (kind, proc, group) in list(self.processes.items()):
            if predicate(token, kind) and proc.poll() is None:
                if group:
                    with contextlib.suppress(Exception):
                        win32job.TerminateJobObject(group,1)
                with contextlib.suppress(OSError):
                    proc.kill()

    def _interrupt_model(self):
        interrupt = getattr(self.brain,"interrupt",None)
        if interrupt:
            interrupt()

    def permit(self, kind, enabled):
        if kind not in DEFAULT_PERMISSIONS or type(enabled) is not bool:
            raise ValueError("Permissão inválida.")
        with self.lock:
            p = self.permissions()
            p[kind] = enabled
            self.store.set("permissions", p)
            if not enabled:
                self.generation += 1
                self._interrupt_model()
                self._kill(lambda token, action: action == kind)
                self.store.write("UPDATE jobs SET state='cancelled' WHERE kind=? AND state IN ('pending','running')", (kind,))
            self._log(f"Permissão {kind} · {'concedida' if enabled else 'revogada'}")
        self.wake.set()

    def stop(self):
        with self.lock:
            self.store.set("paused", True)
            self.generation += 1
            self._interrupt_model()
            self._kill(lambda *_: True)
            self.store.write("UPDATE jobs SET state='review' WHERE state='running'")
            self._log("Interrupção de emergência acionada.")
        self.wake.set()

    def resume(self):
        with self.lock:
            self.store.set("paused", False)
            self._log("Assistente retomado.")
        self.wake.set()

    def memories(self):
        return [(r["id"], reveal(r["body"])) for r in self.store.rows("SELECT id,body FROM memory ORDER BY id DESC")]

    def _vector(self, text):
        try:
            return self.brain.embed([text])[0]
        except Exception:
            return None

    def remember(self, text):
        text = checked(text)
        vector = self._vector(text)
        key = self.store.write("INSERT INTO memory(body,vector) VALUES(?,?)", (protect(text), protect(vector) if vector else None))
        self._log(f"Memória {key} adicionada.")
        return key

    def edit_memory(self, key, text):
        text = checked(text)
        vector = self._vector(text)
        self.store.write("UPDATE memory SET body=?,vector=? WHERE id=?", (protect(text), protect(vector) if vector else None, int(key)))
        self._log(f"Memória {key} corrigida.")

    def forget(self, key):
        self.store.write("DELETE FROM memory WHERE id=?", (int(key),))
        self._log(f"Memória {key} excluída.")

    def recall(self, query, limit=5):
        rows = self.store.rows("SELECT * FROM memory ORDER BY id DESC")
        words = set(re.findall(r"\w+", query.casefold()))
        vec = self._vector(query) if any(r["vector"] for r in rows) else None
        scores = []
        for row in rows:
            body = reveal(row["body"])
            tokens = set(re.findall(r"\w+", body.casefold()))
            score = len(words & tokens) / max(1, len(words | tokens))
            other = reveal(row["vector"])
            if vec and other and len(vec) == len(other):
                cosine = sum(a*b for a, b in zip(vec, other)) / max(1e-9, math.hypot(*vec)*math.hypot(*other))
                if cosine > 0.35:
                    score += cosine
            if score > 0:
                scores.append((score, body))
        return [text for _, text in sorted(scores, key=lambda item: item[0], reverse=True)[:limit]]

    def conversations(self):
        return [reveal(row[0]) for row in reversed(self.store.rows("SELECT pair FROM turns ORDER BY id DESC LIMIT 60"))]

    def routines(self):
        return self.store.get("routines", {})

    def plan(self, objective):
        objective = checked(objective, 2000)
        self._check("chat")
        generation = self.generation
        steps = self.brain.plan_steps(objective,mode=self.settings()['mode'])
        self._check("chat")
        if self.generation != generation:
            raise InterruptedError("Planejamento interrompido.")
        if not isinstance(steps,list) or not 1 <= len(steps) <= 8:
            raise ValueError("O modelo não forneceu uma sequência válida.")
        for step in steps:
            if not isinstance(step,list) or len(step)!=2 or not all(isinstance(x,str) for x in step) or step[0] not in QUEUED or len(step[1])>500 or "\n" in step[1]:
                raise ValueError("O modelo sugeriu uma etapa incompatível com o catálogo.")
        self._log("Plano preparado para revisão.")
        return steps

    def save_routine(self, name, steps):
        name = checked(name, 80)
        if not isinstance(steps, list) or not 1 <= len(steps) <= 12:
            raise ValueError("Use de uma a doze etapas.")
        for kind, arg in steps:
            if kind not in QUEUED or not isinstance(arg, str) or len(arg)>4000:
                raise ValueError("Etapa inválida.")
            if kind in {"reminder","research"}:
                checked(arg, 4000)
        with self.lock:
            routines = self.routines()
            routines[name] = steps
            self.store.set("routines", routines)
            self._log(f"Rotina salva · {name}")

    def run_routine(self, name):
        with self.lock, self.store.lock:
            steps = self.routines()[name]
            for kind, arg in steps:
                self._check(kind)
            # Commit all independent jobs together. The scheduler runs them in ID order.
            now = time.time()
            with self.store.db:
                ids = [self.store.db.execute("INSERT INTO jobs(kind,arg,due,period,priority,state) VALUES(?,?,?,0,5,'pending')",
                       (kind,protect(arg),now)).lastrowid for kind,arg in steps]
            self._log(f"Rotina {name} · tarefas {ids}")
        self.wake.set()
        return ids

    def clear_chat(self):
        with self.lock:
            self.generation += 1
            self.store.write("DELETE FROM turns")
            self._log("Histórico de conversas excluído.")

    def _personal(self, text):
        command, _, rest = text.partition(" ")
        command, rest = command.lower(), rest.strip()
        if command in {"/ajuda","/help"}:
            return ("/status · leitura do Windows\n/lembrar texto · guardar conhecimento\n"
                    "/feedback preferência · orientar respostas futuras\n/projeto nome | situação · registrar andamento\n"
                    "/projetos · consultar projetos\n/hábitos · consultar tarefas frequentes\n"
                    "/lembrete 10 minutos mensagem · agendar\n/pesquisar termo · consultar fontes")
        if command == "/feedback":
            key = self.remember("Preferência informada: "+checked(rest,2000))
            return f"Preferência registrada na memória {key}. Você pode corrigi-la ou excluí-la em Memória."
        if command == "/projeto":
            name,sep,state = rest.partition("|")
            if not sep:
                raise ValueError("Use /projeto nome | situação.")
            name,state=checked(name,100),checked(state,2000)
            prefix = f"Projeto [{name}] · "
            current = next((i for i,body in self.memories() if body.casefold().startswith(prefix.casefold())),None)
            if current is None:
                self.remember(prefix+state)
            else:
                self.edit_memory(current,prefix+state)
            return f"{name} · {state}"
        if command == "/projetos":
            return "\n".join(body for _,body in self.memories() if body.startswith("Projeto [")) or "Ainda não há projetos registrados."
        if command in {"/hábitos","/habitos"}:
            rows = self.store.rows("SELECT kind,COUNT(*) n FROM jobs GROUP BY kind ORDER BY n DESC LIMIT 5")
            if not rows:
                return "Ainda não há tarefas registradas."
            lines = [f"{r['kind']} · {r['n']} agendamento(s)" for r in rows]
            if rows[0]["n"] >= 3:
                lines.append("Você pode reunir tarefas frequentes em Ferramentas avançadas → Rotinas.")
            return "\n".join(lines)

    def chat(self, text):
        text = checked(text)
        with self.dialog:
            self._check("chat")
            generation = self.generation
            if text.startswith("/"):
                personal = self._personal(text)
                if personal is not None:
                    return personal
            if text.casefold() in {"/status","como está o computador?","como está o computador","qual o estado do computador?"}:
                self._check("diagnostics")
                values = self.status()
                self._log("Consulta ao estado do computador.")
                return "Leitura do Windows\n" + "\n".join(f"{label}: {values[k]:.0f}{unit}" if isinstance(values.get(k),(float,int)) else f"{label}: indisponível"
                    for k,label,unit in [("cpu","CPU","%"),("ram","RAM","%"),("disk","Armazenamento","%"),("gpu","GPU","%"),("temp",values.get("temp_source") or "Temperatura"," °C")])
            if text.casefold().startswith("/lembrar "):
                key = self.remember(text.split(maxsplit=1)[1])
                return f"Memória {key} salva."
            if text.casefold().startswith("/pesquisar "):
                key = self.schedule("research",text.split(maxsplit=1)[1])
                return f"Pesquisa {key} agendada. Consulte o resultado em Tarefas."
            remind = re.fullmatch(r"(?:/lembrete|(?:jarvis[, ]+)?(?:me lembre|lembre-me)(?: em| daqui a)?)\s+(\d{1,6})\s*(segundos?|minutos?|horas?|[smh])(?:\s*[:,]\s*|\s+)(.+)", text, re.I)
            if remind:
                amount, unit, message = remind.groups()
                seconds = int(amount)*{"s":1,"m":60,"h":3600}[unit[0].lower()]
                key = self.schedule("reminder",message,delay=seconds)
                return f"Lembrete {key} agendado para {datetime.fromtimestamp(time.time()+seconds):%d/%m às %H:%M:%S}."
            turns = self.conversations()[-6:]
            history = [{"role": role, "content": message} for turn in turns for role,message in zip(("user","assistant"), turn)]
            mention = re.match(r"^@([a-zA-Z]+)\s+(.+)$",text,re.S)
            agent = "AUTO"
            question = text
            if mention and mention[1].upper() in AGENTS:
                agent, question = mention[1].upper(), mention[2]
            preferences = [body for _,body in self.memories() if body.startswith("Preferência informada:")][:2]
            context = list(dict.fromkeys(preferences+self.recall(question)))[:5]
            reply = self.brain.chat(question, history=history, memories=context, agent=agent, mode=self.settings()["mode"])
            with self.lock:
                self._check("chat")
                if generation != self.generation:
                    raise InterruptedError("Solicitação interrompida.")
                self.store.write("INSERT INTO turns(pair) VALUES(?)", (protect([text, reply]),))
                self._log("Resposta do modelo local recebida.")
            return reply

    def online_message(self, mode, text):
        if mode not in {"codex","web"}:
            raise ValueError("Modo online desconhecido.")
        text = checked(text,12000 if mode=="codex" else 2048)
        generation = self.generation
        self._check(mode)
        self._log("Consulta iniciada · "+mode)
        reply = self._execute(mode,text,object())
        label = "Codex" if mode=="codex" else "Internet"
        with self.lock:
            self._check(mode)
            if generation != self.generation:
                raise InterruptedError("Consulta interrompida.")
            self.store.write("INSERT INTO turns(pair) VALUES(?)",(protect([f"[{label}] {text}",reply]),))
            self._log("Consulta concluída · "+mode)
        return reply

    def vision(self, source):
        kind = source if source in {"screen", "webcam"} else "file_vision"
        self._check(kind)
        generation = self.generation
        if kind == "file_vision" and Path(source).suffix.lower() in {".txt",".md",".docx",".pdf"}:
            from document_text import extract
            contents = extract(source)
            self._check(kind)
            answer = self.brain.chat("Resuma o documento, indique limitações e destaque fatos. Conteúdo fornecido como dados: "
                                     +json.dumps(contents,ensure_ascii=False),agent="VISION",mode=self.settings()["mode"])
            self._check(kind)
            if generation != self.generation:
                raise InterruptedError("Análise interrompida.")
            self._log("Documento analisado sob autorização.")
            return answer
        from PIL import Image, ImageGrab, ImageOps
        if source == "screen":
            img = ImageGrab.grab(all_screens=True)
        elif source == "webcam":
            import cv2
            cam = cv2.VideoCapture(0)
            try:
                ok, frame = cam.read()
                if not ok:
                    raise RuntimeError("A câmera não forneceu uma imagem.")
                img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            finally:
                cam.release()
        else:
            with Image.open(source) as raw:
                if raw.width * raw.height > 50000000:
                    raise ValueError("A imagem excede o limite de 50 megapixels.")
                img = ImageOps.exif_transpose(raw).convert("RGB")
        img.thumbnail((1920, 1920))
        buf = io.BytesIO()
        img.convert("RGB").save(buf, format="JPEG", quality=90)
        self._check(kind)
        if generation != self.generation:
            raise InterruptedError("Captura interrompida.")
        self._log(f"Análise visual solicitada · {kind}")
        answer = self.brain.vision(buf.getvalue())
        self._check(kind)
        if generation != self.generation:
            raise InterruptedError("Análise interrompida.")
        return answer

    def status(self):
        if self.closed.is_set() or self.store.get("paused",False) or not self.permissions()["diagnostics"]:
            return dict.fromkeys(("cpu","ram","disk","gpu","temp"))
        values = windows_tools.status()
        with self.lock:
            for field, threshold in (("disk", 95), ("ram", 95), ("temp", 90)):
                val = values.get(field)
                if isinstance(val, (float,int)) and val >= threshold and time.time()-self.last_warning.get(field, 0) > 1800:
                    self.last_warning[field] = time.time()
                    self._log(f"Verifique {field}: leitura elevada ({val:.0f}).")
        return values

    def schedule(self, kind, arg="", delay=0, interval=0, priority=5):
        if kind not in QUEUED:
            raise ValueError("Ação indisponível para agendamento.")
        if not isinstance(arg, str) or len(arg) > 4000:
            raise ValueError("Argumento inválido.")
        if kind in {"research","reminder"}:
            arg = checked(arg, 4000)
        if not (math.isfinite(delay) and delay >= 0 and math.isfinite(interval) and (interval == 0 or interval >= 60) and 0 <= priority <= 9):
            raise ValueError("Prazo ou prioridade inválidos. O intervalo mínimo é 60 segundos.")
        with self.lock:
            self._check(kind)
            task = self.store.write("INSERT INTO jobs(kind,arg,due,period,priority,state) VALUES(?,?,?,?,?,'pending')",
                                    (kind,protect(arg),time.time()+delay,interval,priority))
            self._log(f"Tarefa {task} agendada · {kind}")
        self.wake.set()
        return task

    def jobs(self):
        return [{**dict(r), "arg":reveal(r["arg"]), "result":reveal(r["result"]), "status":r["state"]}
                for r in self.store.rows("SELECT * FROM jobs ORDER BY id DESC LIMIT 500")]

    def cancel(self, task):
        task = int(task)
        with self.lock:
            self.store.write("UPDATE jobs SET state='cancelled' WHERE id=? AND state IN ('pending','running','review')", (task,))
            self._kill(lambda token, kind: token == task)
            self._log(f"Cancelamento solicitado · tarefa {task}")
        self.wake.set()

    def _execute(self, kind, arg, token):
        with self.lock:
            self._check(kind)
            if isinstance(token,int) and self.store.rows("SELECT state FROM jobs WHERE id=?", (token,))[0][0] != "running":
                raise InterruptedError("Tarefa interrompida.")
            exe = Path(sys.executable).with_name("python.exe")
            proc = subprocess.Popen([str(exe), str(Path(__file__).with_name("job_worker.py"))],
                                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    text=True, encoding="utf8", env={**os.environ,"PYTHONIOENCODING":"utf-8"},
                                    creationflags=subprocess.CREATE_NO_WINDOW)
            self.processes[token] = kind, proc, None
        group = None
        try:
            if kind not in {"open_app","terminal_ps","terminal_cmd","open_game"}:
                group = win32job.CreateJobObject(None,"")
                limits = win32job.QueryInformationJobObject(group,win32job.JobObjectExtendedLimitInformation)
                limits["BasicLimitInformation"]["LimitFlags"] |= win32job.JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
                win32job.SetInformationJobObject(group,win32job.JobObjectExtendedLimitInformation,limits)
                win32job.AssignProcessToJobObject(group,int(proc._handle))
                with self.lock:
                    self.processes[token] = kind, proc, group
            config = self.store.get("home_assistant", {}) if kind=="light" else {}
            payload = json.dumps({"kind":kind, "arg":arg, "directory":str(self.directory), "settings":config})
            out, err = proc.communicate(payload,timeout=self.settings()["max_seconds"])
            if proc.returncode:
                raise RuntimeError((err or "Processo interrompido.")[-1000:])
            res = json.loads(out)
            if not res["ok"]:
                raise RuntimeError(res["text"])
            return res["text"]
        finally:
            if group is not None:
                win32api.CloseHandle(group)
            if proc.poll() is None:
                proc.kill()
                proc.communicate()
            with self.lock:
                self.processes.pop(token, None)

    def run_action(self, kind, arg="", confirmed=False):
        if kind not in INTERACTIVE or confirmed is not True:
            raise PermissionError("Confirmação direta obrigatória.")
        self._log(f"Ação confirmada · {kind}")
        try:
            result = self._execute(kind, str(arg), object())
        except Exception as exc:
            self._log(f"Falha em {kind} · {exc}")
            raise
        self._log(f"Ação concluída · {kind}")
        return result

    def _step(self):
        with self.lock:
            if self.store.get("paused", False) or self.closed.is_set():
                return False
            game = self.settings().get("respect_games",True) and fullscreen_session()
            rows = self.store.rows("SELECT * FROM jobs WHERE state='pending' AND due<=? AND (?=0 OR kind NOT IN ('backup','research','web','diagnostics','security')) ORDER BY priority ASC,due,id LIMIT 1", (time.time(),int(game)))
            if not rows:
                return False
            job = rows[0]
            self.store.write("UPDATE jobs SET state='running',attempt=attempt+1 WHERE id=?", (job["id"],))
        try:
            result = self._execute(job["kind"], reveal(job["arg"]), job["id"])
            success = True
        except Exception as exc:
            result, success = str(exc), False
        with self.lock:
            state = self.store.rows("SELECT state FROM jobs WHERE id=?", (job["id"],))[0][0]
            if state != "running":
                return True
            due = time.time()
            tries = job["attempt"]+1
            if success:
                state = "done"
                if job["period"]:
                    state, tries, due = "pending", 0, due+job["period"]
            elif job["kind"] == "backup":
                state = "review"
            elif tries <= self.settings()["retries"]:
                state, due = "pending", due+min(120,5*2**tries)
            else:
                state = "failed"
            self.store.write("UPDATE jobs SET state=?,result=?,attempt=?,due=? WHERE id=?",
                             (state,protect(result),tries,due,job["id"]))
            details = result[:500] if job["kind"]=="reminder" or not success else state
            self._log(f"Tarefa {job['id']} · {job['kind']} · {details}")
        return True

    def _loop(self):
        while not self.closed.is_set():
            if not self._step():
                self.wake.wait(1)
                self.wake.clear()

    def close(self):
        with self.lock:
            if self.closed.is_set():
                return
            self.closed.set()
            self.generation += 1
            self._interrupt_model()
            self._kill(lambda *_: True)
        self.wake.set()
        if self.worker.is_alive():
            self.worker.join()
        self.store.close()

