import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from contextlib import closing
import pytest


@pytest.mark.parametrize("revision", ["007", "008", "009"])
def test_trial_preserves_source(tmp_path, revision):
    source = tmp_path / "backup.db"
    env = dict(os.environ, KH_DB=str(source))
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", revision], env=env, check=True
    )
    with closing(sqlite3.connect(source)) as db:
        db.execute("insert into business(name,identity) values('Synthetic','test')")
        db.commit()
        db.execute("pragma wal_checkpoint(truncate)")
    previous = source.read_bytes()
    target = tmp_path / "trial.db"
    env["KH_DB"] = str(target)
    subprocess.run(
        [
            sys.executable,
            "-c",
            "from desktop.checks import rehearse; from pathlib import Path; import sys; print(rehearse(*map(Path,sys.argv[1:])))",
            str(source),
            str(target),
        ],
        env=env,
        check=True,
    )
    assert previous == source.read_bytes()
    with closing(sqlite3.connect(target)) as db:
        assert db.execute("select version_num from alembic_version").fetchone() == (
            "009",
        )
        assert db.execute("select name from business").fetchone() == ("Synthetic",)


def test_refuse_live_db(tmp_path):
    from desktop.checks import rehearse

    path = tmp_path / "backup.db"
    path.touch()
    Path(str(path) + "-wal").touch()
    with pytest.raises(ValueError):
        rehearse(path, tmp_path / "target.db")
    assert not (tmp_path / "target.db").exists()
