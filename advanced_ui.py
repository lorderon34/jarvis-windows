"""Direct, user-initiated desktop actions and named collections of queued tasks."""
from PySide6.QtCore import QObject, QThread, Signal
from PySide6.QtWidgets import (QComboBox, QDialog, QFormLayout, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QTabWidget, QVBoxLayout, QWidget)

from advanced import LABELS, local_url


class Operation(QThread):
    completed = Signal(str)

    def __init__(self, action, owner):
        super().__init__(owner)
        self.action = action

    def run(self):
        try:
            self.completed.emit(str(self.action()))
        except Exception as exc:
            self.completed.emit(f"Falha · {exc}")


class AdvancedDialog(QDialog):
    def __init__(self, core, parent=None):
        super().__init__(parent)
        self.core = core
        self.setWindowTitle("Ferramentas avançadas · J.A.R.V.I.S.")
        self.resize(650,470)
        outer = QVBoxLayout(self)
        tabs = QTabWidget()
        outer.addWidget(tabs)
        action_page = QWidget()
        form = QFormLayout(action_page)
        self.selector = QComboBox()
        for key, (label,_) in LABELS.items():
            self.selector.addItem(label,key)
        self.arg = QLineEdit()
        self.hint = QLabel()
        self.hint.setWordWrap(True)
        self.selector.currentIndexChanged.connect(self.update_hint)
        self.update_hint()
        form.addRow("Operação",self.selector)
        form.addRow(self.hint)
        form.addRow("Argumento",self.arg)
        self.dispatch = QPushButton("Revisar e executar")
        self.dispatch.clicked.connect(self.execute)
        form.addRow(self.dispatch)
        tabs.addTab(action_page,"Windows e dispositivos")
        routine_page = QWidget()
        form = QFormLayout(routine_page)
        self.names = QComboBox()
        self.names.setEditable(True)
        self.names.addItems(sorted(core.routines()))
        self.steps = QPlainTextEdit()
        self.steps.setPlaceholderText("diagnostics\nreminder Verificar o relatório\nbackup Projetos")
        self.objective = QLineEdit()
        self.objective.setPlaceholderText("Verificar a segurança e lembrar de revisar o diagnóstico")
        self.plan_button = QPushButton("Propor etapas")
        self.plan_button.clicked.connect(self.build_plan)
        form.addRow("Objetivo", self.objective)
        form.addRow(self.plan_button)
        form.addRow("Nome da rotina",self.names)
        form.addRow(QLabel("Uma tarefa por linha. O argumento vem depois do primeiro espaço."))
        form.addRow("Tarefas independentes", self.steps)
        self.names.currentTextChanged.connect(self.read_routine)
        self.read_routine(self.names.currentText())
        save = QPushButton("Salvar rotina")
        save.clicked.connect(self.save_routine)
        run = QPushButton("Agendar tarefas da rotina")
        run.clicked.connect(self.run_routine)
        form.addRow(save,run)
        tabs.addTab(routine_page,"Rotinas")
        home = QWidget()
        form = QFormLayout(home)
        self.address = QLineEdit()
        self.address.setPlaceholderText("https://192.168.1.10:8123")
        self.token = QLineEdit()
        self.token.setEchoMode(QLineEdit.EchoMode.Password)
        form.addRow("Home Assistant", self.address)
        form.addRow("Token de acesso",self.token)
        save = QPushButton("Salvar conexão local")
        save.clicked.connect(self.save_home)
        form.addRow(save)
        tabs.addTab(home,"Integrações")
        self.output = QPlainTextEdit()
        self.output.setReadOnly(True)
        self.output.setMaximumHeight(90)
        outer.addWidget(self.output)
        self.worker = None

    def update_hint(self,*_):
        self.hint.setText(LABELS[self.selector.currentData()][1])

    def execute(self):
        if self.worker and self.worker.isRunning():
            return
        key, arg = self.selector.currentData(), self.arg.text().strip()
        if not self.core.permissions().get(key):
            self.output.setPlainText("Autorize este recurso no painel Permissões.")
            return
        if QMessageBox.question(self,"Confirmar operação",f"{LABELS[key][0]}\n\n{arg}\n\nExecutar agora?") != QMessageBox.StandardButton.Yes:
            return
        self.dispatch.setEnabled(False)
        self.worker = Operation(lambda:self.core.run_action(key,arg,confirmed=True), self)
        self.worker.completed.connect(self.output.setPlainText)
        self.worker.finished.connect(lambda:self.dispatch.setEnabled(True))
        self.worker.start()

    def build_plan(self):
        if self.worker and self.worker.isRunning():
            return
        objective = self.objective.text()
        def propose():
            steps = self.core.plan(objective)
            return "\n".join(f"{k} {a}".rstrip() for k,a in steps)
        def show(text):
            if text.startswith("Falha ·"):
                self.output.setPlainText(text)
            else:
                self.steps.setPlainText(text)
                self.output.setPlainText("Revise as etapas antes de salvar e agendar.")
        self.plan_button.setEnabled(False)
        self.worker = Operation(propose,self)
        self.worker.completed.connect(show)
        self.worker.finished.connect(lambda:self.plan_button.setEnabled(True))
        self.worker.start()

    def reject(self):
        if self.worker is None or not self.worker.isRunning():
            super().reject()

    def read_routine(self,name):
        steps = self.core.routines().get(name,[])
        self.steps.setPlainText("\n".join(f"{k} {a}".rstrip() for k,a in steps))

    def save_routine(self):
        name = self.names.currentText().strip()
        try:
            lines = [line.strip().partition(" ") for line in self.steps.toPlainText().splitlines() if line.strip()]
            self.core.save_routine(name,[(kind,arg) for kind,_,arg in lines])
            if self.names.findText(name)<0:
                self.names.addItem(name)
            self.output.setPlainText("Rotina salva.")
        except Exception as exc:
            self.output.setPlainText(str(exc))

    def run_routine(self):
        try:
            ids = self.core.run_routine(self.names.currentText())
            self.output.setPlainText(f"Tarefas agendadas: {ids}")
        except Exception as exc:
            self.output.setPlainText(str(exc))

    def save_home(self):
        try:
            address = self.address.text().strip()
            local_url(address)
            token = self.token.text().strip()
            if not token:
                raise ValueError("Informe o token de acesso.")
            self.core.store.set("home_assistant",{"ha_url":address,"ha_token":token})
            self.token.clear()
            self.core._log("Configuração do Home Assistant atualizada.")
            self.output.setPlainText("Conexão salva com proteção DPAPI.")
        except Exception as exc:
            self.output.setPlainText(str(exc))

