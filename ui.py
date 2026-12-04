"""Interface do J.A.R.V.I.S. para Windows. Execute com python ui.py."""
from collections import deque
from datetime import datetime
import html
import math
import sys
import threading
import time

from PySide6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF, QRadialGradient
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QGridLayout,
    QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow,
    QMenu, QMessageBox, QPushButton, QScrollArea, QSpinBox, QStackedWidget, QStyle,
    QSystemTrayIcon, QTextBrowser, QVBoxLayout, QWidget,
)
from voice import Voice, profile_file


from pathlib import Path
from PySide6.QtCore import QSize, QDateTime
from PySide6.QtWidgets import QDateTimeEdit
from PySide6.QtGui import QKeySequence, QShortcut
from appearance import Reactor, STYLE, glyph

ICON = Path(__file__).with_name("jarvis.ico")
NAV_ICONS = [0xE8BD,0xE8FD,0xE8F1,0xE890,0xE902,0xE9D9,0xE713]

LABELS = {"web":"Busca na web e leitura de páginas","codex":"Consulta ao Codex online","chat":"Conversa com o modelo","microphone":"Microfone","screen":"Captura da tela",
          "webcam":"Webcam","file_vision":"Leitura visual de arquivo","research":"Pesquisa na internet",
          "reminder":"Lembrete","diagnostics":"Diagnóstico","security":"Segurança do Windows",
          "list_files":"Listar arquivos","backup":"Backup em Documentos","open_app":"Abrir aplicativo",
          "create_folder":"Criar pasta","volume":"Volume do sistema"}
STATUS = {"pending":"Agendada","running":"Em execução","done":"Concluída","failed":"Falhou",
          "cancelled":"Cancelada","review":"Revisão necessária"}
AGENTS = {"SYSTEM":"Aplicativos, dispositivos e arquivos", "SECURITY":"Controles e segurança do Windows",
          "RESEARCH":"Consulta a fontes públicas", "DEVELOPER":"Análise e elaboração de código",
          "AUTOMATION":"Planos, tarefas e rotinas", "VISION":"Imagens, documentos e capturas autorizadas",
          "MEMORY":"Preferências, projetos e conhecimento", "DIAGNOSTICS":"Estado e diagnóstico da máquina",
          "COMMUNICATION":"Redação de mensagens"}


def button(text, action, name=""):
    b = QPushButton(text)
    b.setObjectName(name)
    b.clicked.connect(lambda checked=False: action())
    return b


def row(*widgets):
    layout = QHBoxLayout()
    for widget in widgets:
        layout.addWidget(widget)
    return layout


def spin(low, high, initial, suffix=""):
    w = QSpinBox()
    w.setRange(low, high)
    w.setValue(initial)
    w.setSuffix(suffix)
    return w


def combo(pairs):
    w = QComboBox()
    for value, label in pairs:
        w.addItem(label, value)
    return w


class Dispatch(QObject):
    finished = Signal(str, object, str)


class Window(QMainWindow):
    def __init__(self, core):
        super().__init__()
        self.core = core
        self.prefs = core.settings()
        self.tasks = {}
        self.epoch = 0
        self.closing = False
        self.dispatch = Dispatch(self)
        self.dispatch.finished.connect(self.finished)
        self.voice = Voice(self)
        self.title = QLabel()
        self.title.setObjectName("title")
        self.feedback = QLabel("Pronto")
        self.feedback.setObjectName("note")
        self.feedback.setWordWrap(True)
        self.voice.state.connect(self.feedback.setText)
        self.voice.error.connect(self.notice)
        self.voice.command.connect(self.heard)
        self.voice.ended.connect(self.listen_ended)
        self.tray = None
        self.setWindowTitle("J.A.R.V.I.S. — Central pessoal")
        self.resize(1100,760)
        root = QWidget()
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0,0,0,0)
        outer.setSpacing(0)
        self.setCentralWidget(root)
        rail = QWidget()
        rail.setObjectName('sidebar')
        rail.setFixedWidth(214)
        sidebar = QVBoxLayout(rail)
        sidebar.setContentsMargins(14,24,14,15)
        sidebar.setSpacing(7)
        brand = QLabel("J.A.R.V.I.S.")
        brand.setObjectName("brand")
        logo = QLabel()
        logo.setPixmap(QIcon(str(ICON)).pixmap(36,36))
        lockup = QHBoxLayout()
        lockup.addWidget(logo)
        lockup.addWidget(brand)
        lockup.addStretch()
        sidebar.addLayout(lockup)
        sidebar.addSpacing(22)
        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setIconSize(QSize(20,20))
        sidebar.addWidget(self.nav)
        sidebar.addWidget(button("Ferramentas avançadas",self.advanced,"quiet"))
        self.tray_btn = button("Recolher à bandeja",self.hide,"quiet")
        sidebar.addWidget(self.tray_btn)
        self.stop_btn = button("",self.toggle_pause,"stop")
        sidebar.addWidget(self.stop_btn)
        outer.addWidget(rail)
        content = QVBoxLayout()
        content.setContentsMargins(24,17,24,12)
        content.setSpacing(10)
        outer.addLayout(content,1)
        content.addWidget(self.title)
        self.stack = QStackedWidget()
        content.addWidget(self.stack,1)
        content.addWidget(self.feedback)
        self.build_chat()
        self.build_jobs()
        self.build_memory()
        self.build_vision()
        self.build_agents()
        self.build_activity()
        self.build_settings()
        self.nav.currentRowChanged.connect(self.navigate)
        self.nav.setCurrentRow(0)
        self.create_tray()
        self.sync_pause()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(4000)
        self.screen_timer = QTimer(self)
        self.screen_timer.timeout.connect(lambda: self.visual("screen"))
        self.previous_events = None
        self.refresh()

    def page(self,title):
        item = QListWidgetItem(glyph(NAV_ICONS[self.nav.count()]), title)
        self.nav.addItem(item)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(1,4,6,4)
        layout.setSpacing(10)
        scroll.setWidget(page)
        self.stack.addWidget(scroll)
        return layout

    def navigate(self,n):
        self.stack.setCurrentIndex(n)
        self.title.setText(self.nav.item(n).text())
        if n == 2:
            self.fill_memory()

    def run(self,tag,work,done):
        if tag in self.tasks or self.closing:
            return False
        self.tasks[tag] = done
        def worker():
            try:
                result,error = work(),""
            except Exception as exc:
                result,error = None,str(exc) or type(exc).__name__
            if not self.closing:
                self.dispatch.finished.emit(tag,result,error)
        threading.Thread(target=worker,daemon=True).start()
        return True

    def finished(self,tag,result,error):
        callback = self.tasks.pop(tag,None)
        if tag == "chat":
            self.send_btn.setEnabled(True)
        if error:
            if tag == "vision":
                self.autoscreen.setChecked(False)
            self.notice(error)
        elif callback:
            callback(result)

    def notice(self,message):
        self.feedback.setText(str(message))
        self.statusBar().showMessage(str(message),9000)

    def ask(self, message):
        return QMessageBox.question(self,"Confirmar",message,
              QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
              QMessageBox.StandardButton.No) == QMessageBox.StandardButton.Yes

    def build_chat(self):
        layout = self.page("Conversa")
        self.reactor = Reactor()
        self.voice.level.connect(self.reactor.samples.append)
        hero = QGridLayout(self.reactor)
        hero.setContentsMargins(22,16,12,27)
        headline = QLabel("Como posso ajudar?")
        headline.setStyleSheet("background:transparent;color:#f0faf9;font:600 19pt 'Segoe UI';")
        caption = QLabel("Converse por texto ou ative o microfone.")
        caption.setStyleSheet("background:transparent;color:#bbd1da;")
        hero.addWidget(headline,0,0,Qt.AlignmentFlag.AlignBottom)
        hero.addWidget(caption,1,0,Qt.AlignmentFlag.AlignTop)
        layout.addWidget(self.reactor)
        self.metrics = []
        for key,label,unit in [("cpu","CPU","%"),("gpu","GPU","%"),("ram","RAM","%"),("disk","Disco","%"),("temp","Temp."," °C")]:
            widget = QLabel(f"{label}  ·  —")
            widget.setObjectName("metric")
            self.metrics.append((key,label,unit,widget))
        layout.addLayout(row(*(item[-1] for item in self.metrics)))
        self.chatlog = QTextBrowser()
        self.chatlog.setPlaceholderText("As mensagens aparecem aqui.")
        self.chatlog.setOpenLinks(False)
        self.empty_chat = QWidget()
        self.empty_chat.setObjectName("surface")
        blank = QVBoxLayout(self.empty_chat)
        blank.setContentsMargins(20,16,20,16)
        blank.addStretch()
        heading = QLabel("Por onde quer começar?")
        heading.setObjectName("section")
        blank.addWidget(heading)
        shortcuts = QHBoxLayout()
        for label,code,action in [("Estado do PC",0xE7F4,self.quick_status),
                                  ("Criar lembrete",0xE916,self.quick_reminder),
                                  ("Analisar arquivo",0xE8A5,self.quick_file)]:
            option = button(label,action)
            option.setIcon(glyph(code))
            shortcuts.addWidget(option)
        blank.addLayout(shortcuts)
        blank.addStretch()
        self.chat_area = QStackedWidget()
        self.chat_area.addWidget(self.empty_chat)
        self.chat_area.addWidget(self.chatlog)
        layout.addWidget(self.chat_area,1)
        for a,b in self.core.conversations():
            self.message("Você",a)
            speaker = "Codex" if a.startswith("[Codex] ") else ("Internet" if a.startswith("[Internet] ") else "J.A.R.V.I.S.")
            self.message(speaker,b)
        self.entry = QLineEdit()
        self.entry.setAccessibleName("Mensagem ao J.A.R.V.I.S.")
        self.entry.setMaxLength(12000)
        self.entry.setPlaceholderText("Escreva uma mensagem…")
        self.entry.returnPressed.connect(self.send)
        self.send_btn = button("Enviar",self.send,"accent")
        self.channel = combo([("local","Local"),("web","Internet"),("codex","Codex online")])
        self.channel.setAccessibleName("Destino da mensagem")
        self.channel.currentIndexChanged.connect(self.channel_changed)
        layout.addLayout(row(self.channel,self.entry,self.send_btn))
        self.focus_entry = QShortcut(QKeySequence("Ctrl+L"),self)
        self.focus_entry.activated.connect(self.focus_chat)
        self.listen_btn = button("Ativar escuta",self.toggle_listen)
        self.speak_check = QCheckBox("Ler respostas")
        self.speak_check.setChecked(bool(self.prefs.get("speak",False)))
        self.speak_check.toggled.connect(lambda b: (self.core.configure("speak",b), self.voice.silence() if not b else None))
        layout.addLayout(row(self.listen_btn,self.speak_check,button("Interromper fala",self.voice.silence),
                             button("Limpar conversa",self.clear_chat)))

    def focus_chat(self):
        self.nav.setCurrentRow(0)
        self.entry.setFocus()

    def quick_status(self):
        if self.entry.text().strip():
            self.notice("Envie ou limpe sua mensagem antes de consultar o estado do PC.")
            self.entry.setFocus()
            return
        self.channel.setCurrentIndex(0)
        self.entry.setText("/status")
        self.send()

    def quick_reminder(self):
        self.nav.setCurrentRow(1)
        self.kind.setCurrentIndex(self.kind.findData("reminder"))
        self.arg.setFocus()

    def quick_file(self):
        self.nav.setCurrentRow(3)
        self.choose_file()

    def message(self,who,text):
        self.chat_area.setCurrentWidget(self.chatlog)
        color = "#b99e78" if who=="Você" else "#88d6cf"
        self.chatlog.append(f'<p><b style="color:{color}">{who}</b><br>{html.escape(str(text)).replace(chr(10),"<br>")}</p>')

    def channel_changed(self):
        mode = self.channel.currentData()
        hints = {"local":"Escreva uma mensagem…","web":"Pesquise um assunto ou cole uma URL HTTPS…",
                 "codex":"Enviar esta mensagem ao Codex da sua conta…"}
        self.entry.setPlaceholderText(hints[mode])
        self.entry.setFocus()

    def open_codex_project(self):
        folder = QFileDialog.getExistingDirectory(self,"Abrir pasta no aplicativo Codex")
        if folder:
            from online import open_project
            self.run("codex_app",lambda:open_project(folder),lambda _:self.notice("Projeto enviado ao aplicativo Codex."))

    def send(self):
        text = self.entry.text().strip()
        if not text or "chat" in self.tasks:
            return
        mode = self.channel.currentData()
        if mode != "local" and not self.core.permissions().get(mode):
            detail = ("A mensagem será enviada ao Codex usando sua conta." if mode=="codex" else
                      "Termos de busca são enviados ao Bing. URLs são consultadas diretamente.")
            if not self.ask(detail+" Permitir este recurso? Você pode revogar em Ajustes."):
                return
            self.permission_boxes[mode].setChecked(True)
        self.voice.silence()
        self.entry.clear()
        self.message("Você",text)
        self.send_btn.setEnabled(False)
        self.feedback.setText("Preparando resposta…")
        generation = self.epoch
        def received(reply):
            if self.epoch != generation:
                return
            self.message({"local":"J.A.R.V.I.S.","web":"Internet","codex":"Codex"}[mode],reply)
            self.feedback.setText("Pronto")
            if self.speak_check.isChecked():
                self.voice.say(str(reply),self.lang.currentData())
        self.run("chat",lambda:self.core.chat(text) if mode=="local" else self.core.online_message(mode,text),received)

    def heard(self,text):
        if self.core.settings()["paused"] or not self.core.permissions()["microphone"]:
            return
        self.entry.setText(text)
        if self.channel.currentData() != "local":
            self.notice("Revise a transcrição e clique em Enviar para consultar o serviço online.")
            return
        if "chat" in self.tasks:
            self.notice("Comando transcrito no campo de mensagem. Aguarde a resposta em andamento.")
        else:
            self.send()

    def clear_chat(self):
        if self.ask("Excluir todas as conversas salvas?"):
            self.epoch += 1
            self.core.clear_chat()
            self.voice.silence()
            self.chatlog.clear()
            self.chat_area.setCurrentWidget(self.empty_chat)

    def build_jobs(self):
        layout = self.page("Tarefas")
        self.kind = combo((k,LABELS[k]) for k in ("reminder","web","research","diagnostics","security","backup","list_files"))
        self.arg = QLineEdit()
        self.arg_label = QLabel()
        def update_arg():
            kind = self.kind.currentData()
            label,hint = {"reminder":("Mensagem","O que você quer lembrar?"),
                          "research":("Pesquisa","O que você quer pesquisar na Wikipédia?"),
                          "web":("Consulta","Assunto para buscar ou endereço HTTPS"),
                          "backup":("Origem","Pasta ou arquivo em Documentos"),
                          "list_files":("Pasta","Caminho relativo a Documentos")}.get(kind,("Detalhes","Este diagnóstico dispensa detalhes."))
            self.arg_label.setText(label)
            self.arg.setPlaceholderText(hint)
            self.arg.setEnabled(kind not in {"security","diagnostics"})
        self.kind.currentIndexChanged.connect(update_arg)
        update_arg()
        self.delay = spin(0,525600,0," min")
        self.when_mode = combo([("delay","Daqui a"),("date","Data e hora")])
        self.when_value = QStackedWidget()
        self.when_value.addWidget(self.delay)
        self.when_date = QDateTimeEdit(QDateTime.currentDateTime().addSecs(3600))
        self.when_date.setDisplayFormat("dd/MM/yyyy HH:mm")
        self.when_date.setCalendarPopup(True)
        self.when_date.setAccessibleName("Data e hora local da tarefa")
        self.when_value.addWidget(self.when_date)
        self.when_mode.currentIndexChanged.connect(self.when_value.setCurrentIndex)
        self.interval = spin(0,525600,0," min")
        self.priority = spin(0,9,5)
        form = QFormLayout()
        for label,widget in [("Tipo",self.kind),(self.arg_label,self.arg),("Executar",row(self.when_mode,self.when_value)),
                             ("Repetir a cada (0 = uma vez)",self.interval),("Prioridade (0 = urgente)",self.priority)]:
            form.addRow(label,widget)
        layout.addLayout(form)
        layout.addWidget(button("Agendar tarefa",self.schedule,"accent"))
        self.jobdata = {}
        self.task_search = QLineEdit()
        self.task_search.setPlaceholderText("Buscar por assunto, tipo ou número…")
        self.task_search.setAccessibleName("Buscar tarefas")
        self.task_search.setClearButtonEnabled(True)
        self.task_state = combo([("all","Todos os estados"),*STATUS.items()])
        self.task_state.setAccessibleName("Filtrar tarefas por estado")
        layout.addLayout(row(self.task_search,self.task_state))
        self.joblist = QListWidget()
        layout.addWidget(self.joblist,1)
        self.joblist.currentItemChanged.connect(lambda *_:self.show_job())
        self.job_result = QTextBrowser()
        self.job_result.setMaximumHeight(115)
        layout.addWidget(self.job_result)
        layout.addWidget(button("Cancelar tarefa selecionada",self.cancel_job))
        self.task_search.textChanged.connect(self.render_jobs)
        self.task_state.currentIndexChanged.connect(self.render_jobs)
        self.direct = combo((k,LABELS[k]) for k in ("open_app","create_folder","volume"))
        self.direct_arg = QLineEdit()
        hints = {"open_app":"Calculadora, bloco de notas, explorador ou configurações",
                 "create_folder":"Caminho relativo a Documentos", "volume":"Volume entre 0 e 100"}
        def hint():
            self.direct_arg.setPlaceholderText(hints[self.direct.currentData()])
        self.direct.currentIndexChanged.connect(hint)
        hint()
        layout.addLayout(row(self.direct,self.direct_arg,button("Executar agora",self.direct_action)))

    def direct_action(self):
        kind,arg = self.direct.currentData(),self.direct_arg.text().strip()
        if self.ask(f"Executar “{LABELS[kind]}” com o argumento “{arg}”?"):
            self.run("interactive",lambda:self.core.run_action(kind,arg,confirmed=True),self.notice)

    def schedule(self):
        try:
            delay = self.delay.value()*60
            if self.when_mode.currentData()=="date":
                date = self.when_date.dateTime()
                # Schedule the displayed minute, independently of hidden seconds.
                target = date.toSecsSinceEpoch() - date.time().second()
                delay = target - time.time()
                if not date.isValid() or delay <= 0:
                    raise ValueError("Escolha uma data e hora no futuro.")
            key = self.core.schedule(self.kind.currentData(),self.arg.text() if self.arg.isEnabled() else "",delay,
                                     self.interval.value()*60,self.priority.value())
            self.feedback.setText(f"Tarefa {key} agendada.")
            self.refresh()
        except Exception as exc:
            self.notice(exc)

    def selected_job(self):
        item = self.joblist.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def render_jobs(self,*_):
        old = self.selected_job()
        words = self.task_search.text().casefold().split()
        state = self.task_state.currentData()
        self.joblist.clear()
        self.job_result.clear()
        for job in self.jobdata.values():
            if state != "all" and job["state"] != state:
                continue
            kind = LABELS.get(job["kind"],job["kind"])
            subject = " ".join(str(job.get("arg") or "").split())
            due = datetime.fromtimestamp(job["due"]).strftime("%d/%m/%Y %H:%M")
            status = STATUS.get(job["state"],job["state"])
            details = f"#{job['id']}  {kind} · {subject} · {status} · {due}"
            if not all(word in details.casefold() for word in words):
                continue
            label = f"{kind} · {subject[:75]}" if subject else kind
            item = QListWidgetItem(f"#{job['id']}  {label}   ·   {status}   ·   {due}")
            item.setToolTip(details)
            item.setData(Qt.ItemDataRole.UserRole,job["id"])
            self.joblist.addItem(item)
            if old == job["id"]:
                self.joblist.setCurrentItem(item)
        if self.joblist.count()==0:
            self.job_result.setPlainText("Nenhuma tarefa corresponde aos filtros." if words or state!="all" else "Nenhuma tarefa agendada.")

    def show_job(self):
        data = self.jobdata.get(self.selected_job(),{})
        self.job_result.setPlainText(str(data.get("result") or data.get("arg") or ""))

    def cancel_job(self):
        key = self.selected_job()
        if key is not None and self.ask(f"Cancelar a tarefa {key} e suas repetições?"):
            self.core.cancel(key)
            self.refresh()

    def build_memory(self):
        layout = self.page("Memória")
        self.search = QLineEdit()
        self.search.setPlaceholderText("Pesquisar por significado ou palavras")
        search = lambda: self.run("recall",lambda q=self.search.text():self.core.recall(q),
                                  lambda matches:self.fill_memory(matches))
        self.search.returnPressed.connect(search)
        layout.addLayout(row(self.search,button("Buscar",search),button("Ver todas",self.fill_memory)))
        self.memlist = QListWidget()
        self.memlist.setWordWrap(True)
        layout.addWidget(self.memlist,1)
        layout.addLayout(row(button("Adicionar memória",lambda:self.change_memory(False),"accent"),
                             button("Corrigir",lambda:self.change_memory(True)),button("Excluir",self.delete_memory)))

    def fill_memory(self,matches=None):
        self.memlist.clear()
        for key,text in self.core.memories():
            if matches is None or text in matches:
                item = QListWidgetItem(text)
                item.setData(Qt.ItemDataRole.UserRole,key)
                self.memlist.addItem(item)

    def change_memory(self,edit):
        item = self.memlist.currentItem()
        if edit and not item:
            return
        text,ok = QInputDialog.getMultiLineText(self,"Memória","Informação para lembrar",item.text() if edit else "")
        if ok and text.strip():
            key = item.data(Qt.ItemDataRole.UserRole) if edit else None
            self.run("memory",lambda:self.core.edit_memory(key,text) if edit else self.core.remember(text),
                     lambda _: self.fill_memory())

    def delete_memory(self):
        item = self.memlist.currentItem()
        if item and self.ask("Excluir a memória selecionada?"):
            self.core.forget(item.data(Qt.ItemDataRole.UserRole))
            self.fill_memory()

    def build_vision(self):
        layout = self.page("Visão")
        layout.addLayout(row(button("Analisar tela",lambda:self.visual("screen")),
            button("Analisar webcam",lambda:self.visual("webcam")),button("Abrir arquivo…",self.choose_file)))
        self.autoscreen = QCheckBox("Acompanhar a tela nesta sessão")
        self.screen_interval = spin(15,600,45," s")
        self.autoscreen.toggled.connect(self.toggle_screen)
        self.screen_interval.valueChanged.connect(lambda n:self.screen_timer.setInterval(n*1000))
        layout.addLayout(row(self.autoscreen,self.screen_interval))
        self.vision_output = QTextBrowser()
        self.vision_output.setOpenLinks(False)
        self.vision_output.setPlaceholderText("A interpretação aparecerá aqui após a análise autorizada.")
        layout.addWidget(self.vision_output,1)

    def choose_file(self):
        path,_ = QFileDialog.getOpenFileName(self,"Analisar arquivo","","Arquivos compatíveis (*.png *.jpg *.jpeg *.webp *.bmp *.pdf *.docx *.txt *.md)")
        if path:
            self.visual(path)

    def visual(self,source):
        if self.run("vision",lambda:self.core.vision(source),self.vision_done):
            self.feedback.setText("Analisando captura ou arquivo…")

    def vision_done(self,text):
        self.vision_output.setPlainText(str(text))
        self.feedback.setText("Análise concluída.")

    def toggle_screen(self,on):
        if on:
            if not self.core.permissions().get("screen") or self.core.settings()["paused"]:
                self.notice("Autorize Tela nos ajustes e retome o assistente.")
                self.autoscreen.setChecked(False)
                return
            self.screen_timer.start(self.screen_interval.value()*1000)
            self.visual("screen")
        else:
            self.screen_timer.stop()

    def build_agents(self):
        layout = self.page("Agentes")
        layout.addWidget(button("Abrir projeto no aplicativo Codex…",self.open_codex_project))
        agents = QListWidget()
        for name,desc in AGENTS.items():
            agents.addItem(name + "    ·    " + desc)
        layout.addWidget(agents)
        def consult():
            if agents.currentItem():
                name = agents.currentItem().text().split()[0]
                self.nav.setCurrentRow(0)
                self.entry.setText("@"+name+" ")
                self.entry.setFocus()
        layout.addWidget(button("Consultar agente",consult))

    def build_activity(self):
        layout = self.page("Atividade")
        self.event_filter = combo([("all","Histórico completo"),("notice","Notificações e lembretes")])
        self.event_filter.currentIndexChanged.connect(lambda _: self.show_events(self.previous_events or []))
        layout.addWidget(self.event_filter)
        self.activity = QListWidget()
        self.activity.setWordWrap(True)
        layout.addWidget(self.activity)

    def build_settings(self):
        layout = self.page("Ajustes")
        form = QFormLayout()
        self.mode = combo([("balanced","Equilibrado"),("eco","Econômico"),("performance","Alto desempenho")])
        self.mode.setCurrentIndex(max(0,self.mode.findData(self.prefs["mode"])))
        self.mode.currentIndexChanged.connect(lambda _:self.core.configure("mode",self.mode.currentData()))
        form.addRow("Perfil de processamento",self.mode)
        for key,label,low,high,default in [("max_seconds","Limite por tarefa (s)",2,900,120),
                                           ("retries","Novas tentativas",0,5,2)]:
            field = spin(low,high,int(self.prefs.get(key,default)))
            field.valueChanged.connect(lambda value,k=key:self.core.configure(k,value))
            form.addRow(label,field)
        self.lang = combo([("pt","Português brasileiro"),("en","English")])
        self.lang.setCurrentIndex(max(0,self.lang.findData(self.prefs.get("voice_lang","pt"))))
        self.lang.currentIndexChanged.connect(lambda _:self.voice_setting("voice_lang",self.lang.currentData()))
        form.addRow("Idioma da voz",self.lang)
        self.sens = spin(0,100,int(self.prefs.get("sensitivity",60)),"%")
        self.sens.valueChanged.connect(lambda n:self.voice_setting("sensitivity",n))
        form.addRow("Sensibilidade do microfone",self.sens)
        self.gate = QCheckBox("Suprimir trechos de baixo volume")
        self.gate.setChecked(bool(self.prefs.get("noise_gate",True)))
        self.gate.toggled.connect(lambda b:self.voice_setting("noise_gate",b))
        form.addRow(self.gate)
        self.identify = QCheckBox("Identificar voz cadastrada durante a escuta")
        self.identify.setChecked(bool(self.prefs.get("identify_voice",False)))
        self.identify.toggled.connect(lambda b:self.voice_setting("identify_voice",b))
        form.addRow(self.identify)
        form.addRow(button("Cadastrar minha voz",self.enroll_voice),button("Excluir perfil vocal",self.erase_voice))
        self.startup = QCheckBox("Iniciar ao entrar no Windows")
        self.startup.setChecked(bool(self.prefs.get("auto_start",False)))
        self.startup.toggled.connect(self.autostart)
        form.addRow(self.startup)
        layout.addLayout(form)
        layout.addWidget(QLabel("Permissões de ferramentas"))
        from advanced import LABELS as advanced_labels
        labels = {**LABELS, **{k:v[0] for k,v in advanced_labels.items()}}
        grid = QGridLayout()
        self.permission_boxes = {}
        for n,(kind,enabled) in enumerate(sorted(self.core.permissions().items())):
            check = QCheckBox(labels.get(kind,kind))
            check.setChecked(enabled)
            check.toggled.connect(lambda b,k=kind:self.permission(k,b))
            grid.addWidget(check,n//2,n%2)
            self.permission_boxes[kind] = check
        layout.addLayout(grid)
        layout.addStretch()

    def voice_setting(self,key,value):
        self.voice.stop()
        self.core.configure(key,value)

    def enroll_voice(self):
        if self.voice.running:
            self.notice("Desative a escuta antes de cadastrar uma nova amostra.")
        elif self.ask("Salvar um perfil vocal criptografado neste computador? Após o sinal, fale uma frase de pelo menos oito segundos."):
            self.identify.setChecked(True)
            self.voice.enroll.set()
            self.toggle_listen()
            self.notice("Diga “Jarvis”, aguarde o sinal e leia uma frase longa.")

    def erase_voice(self):
        if self.ask("Excluir o perfil vocal deste computador?"):
            self.voice.stop()
            self.identify.setChecked(False)
            profile_file().unlink(missing_ok=True)

    def autostart(self,on):
        try:
            from windows_tools import set_autostart
            if not self.ask("Alterar a inicialização automática do J.A.R.V.I.S. para este usuário?"):
                raise ValueError("Alteração cancelada.")
            set_autostart(on)
            self.core.configure("auto_start",on)
        except Exception as exc:
            self.startup.blockSignals(True)
            self.startup.setChecked(not on)
            self.startup.blockSignals(False)
            self.notice(exc)

    def permission(self,kind,on):
        if not on:
            self.epoch += 1
        if not on and kind == "chat":
            self.voice.silence()
        if not on and kind == "microphone":
            self.voice.stop()
        if not on and kind == "screen":
            self.autoscreen.setChecked(False)
        self.core.permit(kind,on)

    def toggle_listen(self):
        if self.voice.running:
            self.voice.stop()
            return
        if self.core.settings()["paused"] or not self.core.permissions().get("microphone"):
            self.notice("Autorize o microfone nos ajustes e retome o assistente.")
            return
        self.listen_btn.setText("Desativar escuta")
        self.feedback.setText("Carregando reconhecimento local…")
        self.voice.start(self.lang.currentData(),self.sens.value(),self.gate.isChecked(),self.identify.isChecked())

    def listen_ended(self):
        self.listen_btn.setText("Ativar escuta")
        self.reactor.samples.extend([0.]*64)

    def toggle_pause(self):
        if self.core.settings()["paused"]:
            self.core.resume()
        else:
            self.epoch += 1
            self.voice.stop()
            self.autoscreen.setChecked(False)
            self.core.stop()
        self.sync_pause()

    def sync_pause(self):
        paused = self.core.settings()["paused"]
        self.stop_btn.setText("Retomar assistente" if paused else "Interrupção de emergência")
        self.feedback.setText("Assistente pausado." if paused else "Pronto")

    def advanced(self):
        from advanced_ui import AdvancedDialog
        if not hasattr(self,"tools_dialog"):
            self.tools_dialog = AdvancedDialog(self.core,self)
        self.tools_dialog.show()
        self.tools_dialog.raise_()
        self.tools_dialog.activateWindow()

    def create_tray(self):
        icon = QIcon(str(ICON))
        self.setWindowIcon(icon)
        self.tray_btn.setEnabled(QSystemTrayIcon.isSystemTrayAvailable())
        if self.tray_btn.isEnabled():
            self.tray = QSystemTrayIcon(icon,self)
            self.tray.setToolTip("J.A.R.V.I.S.")
            menu = QMenu(self)
            menu.addAction("Abrir central",self.restore)
            menu.addAction("Interromper ou retomar",self.toggle_pause)
            menu.addAction("Encerrar",self.close)
            self.tray.setContextMenu(menu)
            self.tray.activated.connect(lambda reason: self.restore() if reason in
                (QSystemTrayIcon.ActivationReason.Trigger,QSystemTrayIcon.ActivationReason.DoubleClick) else None)
            self.tray.show()

    def restore(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def refresh(self):
        def fetch():
            return self.core.status(),self.core.jobs(),self.core.history()
        self.run("refresh",fetch,self.refreshed)

    def refreshed(self,bundle):
        status,jobs,history = bundle
        for key,label,unit,widget in self.metrics:
            val = status.get(key)
            reading = f"{val:.0f}{unit}" if isinstance(val,(int,float)) else "—"
            widget.setText(f'<span style="color:#a9b8cb;font-size:9pt">{label}</span><br><span style="color:#f0f5fa;font-size:14pt;font-weight:600">{reading}</span>')
            if key == "temp":
                widget.setToolTip(str(status.get("temp_source") or "Sensor indisponível"))
        new_jobs = {j["id"]:j for j in jobs}
        if self.jobdata != new_jobs:
            self.jobdata = new_jobs
            self.render_jobs()
        if history != self.previous_events:
            self.show_events(history)
            if self.previous_events is not None:
                new = []
                for event in history:
                    if self.previous_events and event == self.previous_events[0]:
                        break
                    if self.is_notification(event):
                        new.append(event)
                if new:
                    self.feedback.setText(new[0])
                    if self.tray:
                        self.tray.showMessage("J.A.R.V.I.S.", "\n".join(new)[:512])
            self.previous_events = history

    @staticmethod
    def is_notification(event):
        return any(word in event for word in (" · reminder · ", "Verifique ", "Falha", " · failed", "Recuperação"))

    def show_events(self,history):
        self.activity.clear()
        self.activity.addItems([event for event in history if self.event_filter.currentData()=="all" or self.is_notification(event)])

    def closeEvent(self,event):
        tools = getattr(self,"tools_dialog",None)
        if tools and getattr(tools,"worker",None) and tools.worker.isRunning():
            self.core.stop()
            self.notice("Interrompendo a operação. Feche a janela após o término.")
            event.ignore()
            return
        self.closing = True
        self.voice.stop()
        self.timer.stop()
        self.screen_timer.stop()
        if self.tray:
            self.tray.hide()
        self.core.close()
        event.accept()


def main():
    from core import Core
    from windows_identity import identify_process, identify_window
    identify_process()
    app = QApplication.instance() or QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    app.setApplicationName("J.A.R.V.I.S.")
    app.setWindowIcon(QIcon(str(ICON)))
    window = Window(Core())
    identify_window(int(window.winId()))
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
