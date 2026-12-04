import tempfile
import unittest
from pathlib import Path

import win32com.client
import win32gui
from win32com.propsys import propsys, pscon

from windows_identity import APP_ID, identify_shortcut, identify_window


class ShellIdentityTest(unittest.TestCase):
    def test_window_and_shortcut_share_taskbar_identity(self):
        hwnd = win32gui.CreateWindowEx(0, "STATIC", "Jarvis identity test", 0, 0, 0, 1, 1, 0, 0, 0, None)
        try:
            identify_window(hwnd)
            window_store = propsys.SHGetPropertyStoreForWindow(hwnd, propsys.IID_IPropertyStore)
            self.assertEqual(window_store.GetValue(pscon.PKEY_AppUserModel_ID).GetValue(), APP_ID)
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "JARVIS.lnk"
                link = win32com.client.Dispatch("WScript.Shell").CreateShortcut(str(path))
                link.TargetPath = str(Path(__file__).resolve())
                link.Save()
                identify_shortcut(path)
                store = propsys.SHGetPropertyStoreFromParsingName(str(path), None, 0, propsys.IID_IPropertyStore)
                self.assertEqual(store.GetValue(pscon.PKEY_AppUserModel_ID).GetValue(), APP_ID)
                del store
        finally:
            win32gui.DestroyWindow(hwnd)
