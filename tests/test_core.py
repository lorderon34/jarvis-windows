import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from core import Core


class CoordinatorTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.core = Core(self.temp.name, start_worker=False)
        self.core.brain.embed = lambda texts: [[1,0] for text in texts]

    def tearDown(self):
        self.core.close()
        self.temp.cleanup()

    def test_queued_reminder_audit_and_encryption(self):
        key = self.core.schedule("reminder","conteúdo confidencial")
        self.assertTrue(self.core._step())
        job = self.core.jobs()[0]
        self.assertEqual((job["id"],job["state"],job["result"]), (key,"done","conteúdo confidencial"))
        self.assertIn("conteúdo confidencial",self.core.history()[0])
        for f in Path(self.temp.name).glob("jarvis.db*"):
            self.assertNotIn("conteúdo confidencial".encode(),f.read_bytes())

    def test_revoke_cancels_pending_and_blocks_repeat(self):
        self.core.schedule("reminder","x",interval=60)
        self.core.permit("reminder",False)
        self.assertEqual(self.core.jobs()[0]["state"],"cancelled")
        with self.assertRaises(PermissionError):
            self.core.schedule("reminder","x")

    def test_safe_chat_injection_boundary(self):
        self.core.brain.chat = lambda *a, **kw: "/pesquisar segredos"
        answer = self.core.chat("olá")
        self.assertEqual(answer,"/pesquisar segredos")
        self.assertEqual(self.core.jobs(),[])
        self.assertEqual(self.core.conversations(),[["olá",answer]])
        self.core.clear_chat()
        self.assertEqual(self.core.conversations(),[])

    def test_memory_edit_delete(self):
        key = self.core.remember("Projeto de astronomia")
        self.assertEqual(self.core.recall("astronomia"),["Projeto de astronomia"])
        self.core.edit_memory(key,"Projeto de pintura")
        self.core.forget(key)
        self.assertEqual(self.core.memories(),[])

    def test_restart_interrupted_read_and_backup(self):
        self.core.permit("backup",True)
        for kind in ("backup","diagnostics"):
            self.core.schedule(kind,"x")
        self.core.store.write("UPDATE jobs SET state='running'")
        self.core.close()
        self.core = Core(self.temp.name,start_worker=False)
        self.assertEqual({j["kind"]:j["state"] for j in self.core.jobs()}, {"backup":"review","diagnostics":"pending"})

    def test_emergency_persists_and_resume(self):
        self.core.stop()
        self.core.close()
        self.core = Core(self.temp.name,start_worker=False)
        with self.assertRaises(PermissionError):
            self.core.schedule("reminder","x")
        self.core.resume()
        self.assertGreater(self.core.schedule("reminder","x"),0)

    def test_routine_all_or_none(self):
        self.core.save_routine("rotina",[("diagnostics",""),("research","lua")])
        with self.assertRaises(PermissionError):
            self.core.run_routine("rotina")
        self.assertEqual(self.core.jobs(),[])
        self.core.permit("research",True)
        self.assertEqual(len(self.core.run_routine("rotina")),2)

    def test_stop_while_active(self):
        import threading
        import subprocess
        import sys
        actual = subprocess.Popen
        entered = threading.Event()
        def slow(*args,**kwargs):
            proc = actual([sys.executable,"-c","import time;time.sleep(60)"],**kwargs)
            entered.set()
            return proc
        self.core.schedule("reminder","x")
        with patch("core.subprocess.Popen",side_effect=slow):
            worker = threading.Thread(target=self.core._step)
            worker.start()
            self.assertTrue(entered.wait(3))
            self.core.stop()
            worker.join(4)
            self.assertFalse(worker.is_alive())
            self.assertEqual(self.core.jobs()[0]["state"],"review")

    def test_second_instance_denied(self):
        with self.assertRaises(RuntimeError):
            Core(self.temp.name,start_worker=False)

    def test_interactive_gate(self):
        with self.assertRaises(PermissionError):
            self.core.run_action("volume","10",confirmed=False)
        with self.assertRaises(ValueError):
            self.core.schedule("terminal_ps","")
        self.assertIn("Lembrete",self.core.chat("Me lembre em 3 minutos de alongar"))
        self.assertEqual(self.core.jobs()[0]["arg"],"de alongar")
        self.assertEqual(self.core.jobs()[0]["kind"],"reminder")

