import tempfile
import subprocess
from types import SimpleNamespace
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import bootstrap
import windows_tools as win


class WindowsToolsTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.docs = self.root / "Documentos"
        self.docs.mkdir()
        for name, folder in (("documents", self.docs), ("data_dir", self.root / "dados")):
            override = patch.object(win, name, return_value=folder)
            override.start()
            self.addCleanup(override.stop)

    def test_folder_backup_and_listing(self):
        win.create_folder("Projeto")
        (self.docs / "Projeto/medição.txt").write_bytes(b"feito")
        self.assertEqual("medição.txt", win.list_files("Projeto"))
        win.backup("Projeto")
        output, = (self.root / "dados/Backups").glob("*.zip")
        with zipfile.ZipFile(output) as archive:
            self.assertEqual(b"feito", archive.read("Projeto/medição.txt"))

    def test_blocks_paths_outside_documents_and_device_names(self):
        for path in ("../outro", "C:/Windows", "dados:secreto", "nul.txt", "x*/y"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                win.safe_path(path)

    def test_rejects_unc_and_root_backup(self):
        with self.assertRaises(ValueError):
            win.safe_path(r"\\server\share")
        with self.assertRaises(ValueError):
            win.backup(".")

    def test_partial_archive_removed(self):
        with self.assertRaises(FileNotFoundError):
            win.backup("ausente")
        self.assertEqual([], list((self.root/"dados/Backups").iterdir()))

    def test_invalid_app_and_volume_before_dispatch(self):
        with self.assertRaises(ValueError):
            win.open_app("powershell")
        with self.assertRaises(ValueError):
            win.volume("101")

    def test_atomic_version_switch(self):
        ids = ["20261204-123456-1234abcd","20261204-123457-1234abcd"]
        bootstrap.write_state(self.root,ids[0],None)
        bootstrap.write_state(self.root,ids[1],ids[0])
        self.assertEqual({"current": ids[1], "previous": ids[0]}, bootstrap.read_state(self.root))
        previous_exe = self.root / "releases" / ids[0] / ".venv/Scripts/python.exe"
        previous_exe.parent.mkdir(parents=True)
        previous_exe.touch()
        with patch("builtins.print"):
            bootstrap.dispatch(SimpleNamespace(root=self.root, command="rollback"))
        self.assertEqual({"current": ids[0], "previous": ids[1]}, bootstrap.read_state(self.root))

    def test_rejects_corrupt_pointer(self):
        (self.root/"versions.json").write_text('{"current":"../arquivo"}',encoding="ascii")
        with self.assertRaises(ValueError):
            bootstrap.read_state(self.root)

    def test_launcher_propagates_error_status(self):
        process = subprocess.run(
            [str(bootstrap.SOURCE / "python312.cmd"), "unknown-command"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )
        self.assertEqual(process.returncode, 2)
