from dataclasses import dataclass

from station_http import conflict, identifier, integer, missing


@dataclass(frozen=True)
class PrintRun:
    batch_id: str
    width: int
    height: int


def create_run_schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS print_runs (
        batch_id TEXT PRIMARY KEY,
        width INTEGER NOT NULL CHECK(width > 0),
        height INTEGER NOT NULL CHECK(height > 0)
    )''')


def register_run(db, batch_id, width, height):
    run = PrintRun(identifier(batch_id), integer(width), integer(height))
    db.execute('''INSERT INTO print_runs VALUES (?, ?, ?)
        ON CONFLICT(batch_id) DO NOTHING''', (run.batch_id, run.width, run.height))
    if read_run(db, batch_id) != run:
        raise conflict('batch_conflict')
    return run


def read_run(db, batch_id):
    row = db.execute('SELECT * FROM print_runs WHERE batch_id = ?', (identifier(batch_id),)).fetchone()
    if row is None:
        raise missing('unknown_batch')
    return PrintRun(**row)
