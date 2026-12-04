"""Process entry point for a single catalogued task. No dynamic code or shell."""
import json
import sys
from pathlib import Path


def execute(kind, arg, directory, settings=None):
    if kind == "codex":
        from online import ask_codex
        return ask_codex(arg)
    if kind == "web":
        from online import read_page, search
        if arg.lower().startswith(("http://","https://")):
            return read_page(arg)
        hits = search(arg)
        return "\n\n".join(f"{h['title']}\n{h['summary']}\n{h['url']}" for h in hits) or "Nenhum resultado encontrado."
    from advanced import LABELS, run
    if kind in LABELS:
        return run(kind,arg,settings or {})
    if kind == "reminder":
        return arg
    if kind == "research":
        from intelligence import Intelligence
        hits = Intelligence(Path(directory)).research(arg)
        return "\n\n".join(f"{h['title']}\n{h['summary']}\n{h['url']}" for h in hits) or "Nenhuma fonte encontrada."
    from windows_tools import ACTIONS
    return ACTIONS[kind](arg)


if __name__ == "__main__":
    try:
        result = execute(**json.load(sys.stdin))
        print(json.dumps({"ok": True, "text": str(result)[:40000]}))
    except Exception as exc:
        print(json.dumps({"ok": False, "text": str(exc)[:2000]}))

