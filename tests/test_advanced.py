import tempfile
import unittest
from pathlib import Path

from advanced import local_url, run
from document_text import extract


class ToolsTest(unittest.TestCase):
    def test_copy_without_overwrite(self):
        with tempfile.TemporaryDirectory() as di:
            src, dst = Path(di)/"a.txt", Path(di)/"b.txt"
            src.write_text("teste")
            self.assertIn("concluída",run("copy_file",f"{src} | {dst}",{}))
            self.assertEqual(dst.read_text(),"teste")
            with self.assertRaises(FileExistsError):
                run("copy_file",f"{src} | {dst}",{})

    def test_script_is_fixed_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as di:
            ps = Path(di)/"diag.ps1"
            run("diagnostic_script",str(ps),{})
            self.assertTrue(ps.read_text().startswith("Get-Process"))
            with self.assertRaises(FileExistsError):
                run("diagnostic_script",str(ps),{})

    def test_command_uses_catalog(self):
        self.assertIn("Windows",run("diagnostic_command","cmd",{}))
        with self.assertRaises(ValueError):
            run("diagnostic_command","invalid",{})

    def test_home_assistant_local_only(self):
        self.assertEqual(local_url("https://192.168.1.2:8123").port,8123)
        for address in ("https://1.1.1.1","http://example.com","https://127.0.0.1@1.1.1.1"):
            with self.assertRaises(ValueError):
                local_url(address)

    def test_document_formats(self):
        import zipfile
        with tempfile.TemporaryDirectory() as di:
            doc = Path(di)/"sample.docx"
            with zipfile.ZipFile(doc,"w") as f:
                f.writestr("word/document.xml",'<w:p xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:t>Olá</w:t></w:p>')
            self.assertEqual(extract(doc),"Olá")

