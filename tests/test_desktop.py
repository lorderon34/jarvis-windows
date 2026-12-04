"""Fluxos da janela sem exibir a janela nem abrir dispositivos do usuário."""
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from core import Core
from ui import Window
from voice import speaker_match


class DesktopTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.core = Core(self.temp.name,start_worker=False)
        self.core.status = lambda: {"cpu":7,"ram":15,"disk":57,"gpu":0,"temp":42,"temp_source":"Teste"}
        self.tray = patch("ui.QSystemTrayIcon.isSystemTrayAvailable", return_value=False)
        self.tray.start()
        self.ui = Window(self.core)
        self.ui.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.ui.show()
        self.drain()

    def drain(self):
        until = time.monotonic()+5
        while self.ui.tasks and time.monotonic()<until:
            self.app.processEvents()
            time.sleep(.01)
        self.assertFalse(self.ui.tasks)
        self.app.processEvents()

    def tearDown(self):
        self.drain()
        self.ui.close()
        self.tray.stop()
        self.temp.cleanup()

    def test_send_schedule_cancel_and_emergency(self):
        self.ui.entry.setText("/status")
        self.ui.send_btn.click()
        self.drain()
        self.assertIn("CPU: 7%",self.ui.chatlog.toPlainText())
        self.assertEqual("Teste",self.ui.metrics[-1][-1].toolTip())
        self.ui.nav.setCurrentRow(1)
        self.ui.arg.setText("Revisar orçamento")
        self.ui.schedule()
        self.drain()
        self.assertEqual(self.ui.joblist.count(),1)
        self.ui.joblist.setCurrentRow(0)
        self.assertIn("Revisar",self.ui.job_result.toPlainText())
        with patch.object(self.ui,"ask",return_value=True):
            self.ui.cancel_job()
        self.drain()
        self.assertIn("Cancelada",self.ui.joblist.currentItem().text())
        self.ui.stop_btn.click()
        self.assertTrue(self.core.settings()["paused"])
        self.ui.stop_btn.click()
        self.assertFalse(self.core.settings()["paused"])

    def test_permission_and_documents(self):
        self.ui.toggle_listen()
        self.assertFalse(self.ui.voice.running)
        self.assertIn("Autorize",self.ui.feedback.text())
        self.ui.autoscreen.setChecked(True)
        self.assertFalse(self.ui.screen_timer.isActive())
        with patch.object(self.core,"vision",return_value="Texto reconhecido") as read:
            self.ui.visual("documento.pdf")
            self.drain()
            read.assert_called_once_with("documento.pdf")
            self.assertEqual(self.ui.vision_output.toPlainText(),"Texto reconhecido")

    def test_profile_and_memory(self):
        self.assertFalse(speaker_match([],[]))
        self.assertTrue(speaker_match([1,0],[1,0]))
        self.assertFalse(speaker_match([1,0],[0,1]))
        with patch.object(self.core,"_vector",return_value=None):
            self.core.remember("Prefiro café")
        self.ui.nav.setCurrentRow(2)
        self.assertEqual("Prefiro café",self.ui.memlist.item(0).text())
        self.ui.memlist.setCurrentRow(0)
        with patch.object(self.ui,"ask",return_value=True):
            self.ui.delete_memory()
        self.assertEqual(0,self.ui.memlist.count())

    def test_inicio_atalhos_e_rascunho(self):
        self.assertFalse(self.ui.windowIcon().isNull())
        self.assertEqual(self.ui.chat_area.currentWidget(),self.ui.empty_chat)
        self.ui.entry.setText("pergunta em edição")
        self.ui.quick_status()
        self.assertEqual(self.ui.entry.text(),"pergunta em edição")
        self.ui.quick_reminder()
        self.assertEqual(self.ui.nav.currentRow(),1)
        self.assertEqual(self.ui.kind.currentData(),"reminder")
        self.ui.focus_chat()
        self.ui.entry.clear()
        self.ui.quick_status()
        self.drain()
        self.assertEqual(self.ui.chat_area.currentWidget(),self.ui.chatlog)
        with patch.object(self.ui,"ask",return_value=True):
            self.ui.clear_chat()
        self.assertEqual(self.ui.chat_area.currentWidget(),self.ui.empty_chat)

    def test_calendar_and_task_filters(self):
        from PySide6.QtCore import QDateTime
        date = QDateTime.currentDateTime().addDays(1)
        self.ui.when_mode.setCurrentIndex(1)
        self.ui.when_date.setDateTime(date)
        self.ui.arg.setText("Revisar orçamento")
        self.ui.schedule()
        self.drain()
        task, = self.core.jobs()
        self.assertAlmostEqual(task["due"],date.toSecsSinceEpoch()-date.time().second(),delta=1)
        self.assertIn("Revisar orçamento",self.ui.joblist.item(0).text())
        self.ui.task_search.setText("orçamento revisar")
        self.assertEqual(self.ui.joblist.count(),1)
        self.ui.task_state.setCurrentIndex(self.ui.task_state.findData("cancelled"))
        self.assertEqual(self.ui.joblist.count(),0)
        self.assertIn("filtros",self.ui.job_result.toPlainText())
        self.ui.when_date.setDateTime(date.addDays(-2))
        self.ui.schedule()
        self.assertIn("futuro",self.ui.feedback.text())
        self.assertEqual(len(self.core.jobs()),1)
