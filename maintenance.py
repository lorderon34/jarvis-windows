"""Checks and snapshot recovery for the encrypted user profile."""
import argparse
import contextlib
import msvcrt
import os
import sqlite3
import shutil
import tempfile
from datetime import datetime
from pathlib import Path


@contextlib.contextmanager
def connection(path, readonly=True):
    if readonly and not path.is_file():
        raise FileNotFoundError(path)
    db = sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True) if readonly else sqlite3.connect(path)
    try:
        yield db
    finally:
        db.close()


def check(path):
    with connection(path) as db:
        result = db.execute("PRAGMA quick_check").fetchall()
        if result != [("ok",)]:
            raise ValueError(f"Falha de integridade: {result[:3]}")
        names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"memory","turns","events","jobs","kv"} <= names:
            raise ValueError("Banco incompatível com J.A.R.V.I.S.")
        from storage import reveal
        for query in ("SELECT v FROM kv","SELECT body FROM memory","SELECT pair FROM turns",
                      "SELECT body FROM events","SELECT arg FROM jobs","SELECT result FROM jobs WHERE result IS NOT NULL"):
            for row in db.execute(query):
                reveal(row[0])


def snapshot(root):
    snapshots = root / "snapshots"
    snapshots.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=snapshots,suffix=".tmp",delete=False) as f:
        partial = Path(f.name)
    try:
        with connection(root/"jarvis.db") as src, connection(partial,False) as dst:
            src.backup(dst)
            dst.execute("PRAGMA journal_mode=DELETE")
        check(partial)
        dest = snapshots / f"jarvis-{datetime.now():%Y%m%d-%H%M%S-%f}.sqlite"
        partial.rename(dest)
        return dest
    finally:
        partial.unlink(missing_ok=True)


def restore(root,copy):
    check(copy)
    root.mkdir(parents=True,exist_ok=True)
    with (root/"instance.lock").open("a+b") as guard:
        guard.seek(0)
        try:
            msvcrt.locking(guard.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:
            raise RuntimeError("Feche o J.A.R.V.I.S. pela bandeja antes de restaurar.")
        db = root / "jarvis.db"
        try:
            prior = snapshot(root) if db.exists() else None
        except (sqlite3.Error, ValueError):
            # Retain every byte of a damaged profile even when SQLite cannot open it.
            prior = root/"snapshots"/f"danificado-{datetime.now():%Y%m%d-%H%M%S-%f}"
            prior.mkdir(parents=True)
            staging = root/(prior.name+".tmp")
            with connection(copy) as src, connection(staging,False) as dest:
                src.backup(dest)
                dest.execute("PRAGMA journal_mode=DELETE")
            check(staging)
            moved = []
            try:
                for item in (db, Path(str(db)+"-wal"), Path(str(db)+"-shm"),Path(str(db)+"-journal")):
                    if item.exists():
                        item.rename(prior/item.name)
                        moved.append(item)
                staging.replace(db)
            except OSError:
                for item in reversed(moved):
                    (prior/item.name).replace(item)
                raise
            finally:
                staging.unlink(missing_ok=True)
            return prior
        # The SQLite backup API makes the target replacement a single transaction,
        # including any WAL state from a previous clean shutdown.
        with connection(copy) as src, connection(db,False) as dest:
            src.backup(dest)
        check(db)
        return prior


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action",choices=["check","snapshot","restore"])
    cli.add_argument("--data-dir",type=Path,default=Path(os.environ["LOCALAPPDATA"])/"JARVIS"/"data")
    cli.add_argument("--from-file",type=Path)
    args = cli.parse_args()
    try:
        if args.action == "check":
            check(args.data_dir/"jarvis.db")
            print("Integridade e descriptografia verificadas.")
        elif args.action == "snapshot":
            print(snapshot(args.data_dir))
        elif not args.from_file:
            cli.error("Informe --from-file com a cópia desejada.")
        else:
            print("Banco restaurado. Cópia do estado anterior:",restore(args.data_dir,args.from_file))
    except (OSError,sqlite3.Error,ValueError,RuntimeError) as exc:
        cli.exit(1,f"{exc}\n")

