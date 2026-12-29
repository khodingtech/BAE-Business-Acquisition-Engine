import sqlite3, sys
from pathlib import Path
from contextlib import closing


def copy(source, destination, *, quiet=False):
    # Publish only fully verified files. An interrupted process leaves a private partial.
    import os, uuid

    target = Path(destination)
    tmp = target.with_name("." + uuid.uuid4().hex + ".partial")
    try:
        _write(source, tmp)
        os.link(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)
    if not quiet:
        print("Verified", destination)


def _write(source, destination):
    with closing(
        sqlite3.connect(Path(source).resolve().as_uri() + "?mode=ro", uri=True)
    ) as src:
        src.execute("select version_num from alembic_version").fetchone()
        target = Path(destination)
        target.touch(exist_ok=False)
        with closing(sqlite3.connect(target)) as db:
            src.backup(db)
            with db:
                db.execute("update owner set token=null")
                if db.execute(
                    "select 1 from sqlite_master where type='table' and name='employee'"
                ).fetchone():
                    db.execute("update employee set token=null")
            if (
                db.execute("pragma integrity_check").fetchall() != [("ok",)]
                or db.execute("pragma foreign_key_check").fetchall()
            ):
                raise ValueError("Invalid snapshot. Do not use.")


if __name__ == "__main__":
    copy(*sys.argv[1:])
