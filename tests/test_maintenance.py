import tempfile
import unittest
from pathlib import Path

from storage import Store, protect, reveal
from maintenance import check, restore, snapshot


class MaintenanceTest(unittest.TestCase):
    def test_snapshot_locked_restore_and_corruption_recovery(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            store = Store(root)
            store.set("mode","pessoal")
            backup = snapshot(root)
            store.set("mode","mudou")
            with self.assertRaises(RuntimeError):
                restore(root,backup)
            store.close()
            prior = restore(root,backup)
            check(prior)
            store = Store(root)
            self.assertEqual(store.get("mode"),"pessoal")
            store.close()
            (root/"jarvis.db").write_bytes(b"corrupt")
            prior = restore(root,backup)
            self.assertEqual((prior/"jarvis.db").read_bytes(),b"corrupt")
            check(root/"jarvis.db")

