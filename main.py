"""Entrada do aplicativo para Windows."""
import ctypes
import os
import sys
import threading
from pathlib import Path

if __name__ == "__main__":
    try:
        from runtime import start_service
        from ui import main
        threading.Thread(target=start_service, daemon=True).start()
        sys.exit(main())
    except Exception:
        import traceback
        detail = traceback.format_exc()
        if sys.stderr:
            sys.stderr.write(detail)
        else:
            log = Path(os.environ["LOCALAPPDATA"]) / "JARVIS" / "startup.log"
            log.parent.mkdir(exist_ok=True, parents=True)
            log.write_text(detail, encoding="utf-8")
            ctypes.windll.user32.MessageBoxW(0, f"Erro ao iniciar. Consulte {log}", "J.A.R.V.I.S.", 16)
        sys.exit(1)
