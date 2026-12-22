"""engine/db.py on a cold start: sessions and processes that build the database at the same time.

Streamlit Community Cloud started two sessions at once on a fresh deploy; both built the same file
and one crashed with "Catalog write-write conflict on create with Schema main View main LFA1".
"""

import shutil
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from engine import db

ROOT = Path(__file__).resolve().parent.parent
NUMBERS = (
    "SELECT count(*), round(sum(spend), 2), (SELECT count(*) FROM clean_vendors) FROM po_lines"
)


def _fresh_copy(world, folder: Path) -> Path:
    """The generated parquet files with no database built yet, as on a new deploy."""
    for file in world.raw_dir.glob("*.parquet"):
        shutil.copy(file, folder / file.name)
    assert not list(folder.glob("yupana_*"))
    return folder


def _numbers(folder: Path) -> tuple:
    con = db.connect(folder)
    try:
        return tuple(con.execute(NUMBERS).fetchall()[0])
    finally:
        con.close()


def _one_file_and_no_drafts(folder: Path) -> None:
    assert len(list(folder.glob("yupana_*.duckdb"))) == 1
    assert not list(folder.glob("*.tmp")) and not list(folder.glob("*.wal"))


def test_four_sessions_starting_at_once_all_get_the_same_database(one_world, tmp_path):
    folder = _fresh_copy(one_world, tmp_path)
    together = threading.Barrier(4)

    def session(_):
        together.wait()  # all four reach the build at the same moment
        return db.build(folder), _numbers(folder)

    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(session, range(4)))
    assert len({path for path, _ in results}) == 1
    expected = tuple(one_world.con.execute(NUMBERS).fetchall()[0])
    assert all(numbers == expected for _, numbers in results)
    _one_file_and_no_drafts(folder)


def test_two_processes_starting_at_once_both_succeed_with_the_same_numbers(one_world, tmp_path):
    folder = _fresh_copy(one_world, tmp_path)
    code = (
        "import sys; from pathlib import Path; from engine import db; "
        "con = db.connect(Path(sys.argv[1])); "
        f"print(tuple(con.execute({NUMBERS!r}).fetchall()[0]))"
    )
    started = [
        subprocess.Popen([sys.executable, "-c", code, str(folder)], cwd=ROOT,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        for _ in range(2)
    ]  # fmt: skip
    outputs = [process.communicate(timeout=300) for process in started]
    for process, (_, errors) in zip(started, outputs, strict=True):
        assert process.returncode == 0, errors
    expected = str(tuple(one_world.con.execute(NUMBERS).fetchall()[0]))
    assert [out.strip() for out, _ in outputs] == [expected, expected]
    _one_file_and_no_drafts(folder)


def test_an_existing_database_is_reused_not_built_again(one_world, tmp_path):
    folder = _fresh_copy(one_world, tmp_path)
    path = db.build(folder)
    made = path.stat().st_mtime_ns
    assert db.build(folder) == path and path.stat().st_mtime_ns == made
