"""Give the installed shortcut and the Qt window the same Windows shell identity."""
import ctypes
import os
from pathlib import Path

import pythoncom
from win32com.propsys import propsys, pscon


APP_ID = "JarvisDesktop.Jarvis"


def identify_process():
    set_id = ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID
    set_id.argtypes = [ctypes.c_wchar_p]
    set_id.restype = ctypes.c_long
    result = set_id(APP_ID)
    if result < 0:
        raise OSError(f"AppUserModelID: HRESULT {result:#x}")


def put(store, key, value):
    store.SetValue(key, propsys.PROPVARIANTType(value, pythoncom.VT_LPWSTR))


def identify_window(hwnd):
    root = Path(os.environ["LOCALAPPDATA"]) / "JARVIS"
    store = propsys.SHGetPropertyStoreForWindow(hwnd, propsys.IID_IPropertyStore)
    launcher = root / "JARVIS.exe"
    if launcher.is_file():
        put(store, pscon.PKEY_AppUserModel_RelaunchCommand, f'"{launcher}"')
        put(store, pscon.PKEY_AppUserModel_RelaunchDisplayNameResource, "J.A.R.V.I.S.")
        put(store, pscon.PKEY_AppUserModel_RelaunchIconResource, f"{launcher},0")
    put(store, pscon.PKEY_AppUserModel_ID, APP_ID)
    store.Commit()


def identify_shortcut(path):
    store = propsys.SHGetPropertyStoreFromParsingName(str(path), None, 2, propsys.IID_IPropertyStore)
    put(store, pscon.PKEY_AppUserModel_ID, APP_ID)
    store.Commit()
