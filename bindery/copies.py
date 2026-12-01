import json
from dataclasses import dataclass

from station_http import identifier, json_text, missing


@dataclass(frozen=True)
class Copy:
    copy_id: str
    receipt_id: int
    required_slots: tuple[str, ...]
    complete: bool


def create_copy_schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS copies (
        copy_id TEXT PRIMARY KEY,
        receipt_id INTEGER NOT NULL REFERENCES receipts(receipt_id),
        required_slots TEXT NOT NULL,
        complete INTEGER NOT NULL DEFAULT 0 CHECK (complete IN (0, 1))
    )''')


def find_copy(db, copy_id):
    row = db.execute('SELECT * FROM copies WHERE copy_id = ?', (identifier(copy_id),)).fetchone()
    if row is None:
        return None
    return Copy(row['copy_id'], row['receipt_id'], tuple(json.loads(row['required_slots'])), bool(row['complete']))


def read_copy(db, copy_id):
    copy = find_copy(db, copy_id)
    if copy is None:
        raise missing('unknown_copy')
    return copy


def create_copy(db, copy_id, receipt_id, required_slots):
    db.execute('INSERT INTO copies (copy_id, receipt_id, required_slots) VALUES (?, ?, ?)',
               (copy_id, receipt_id, json_text(required_slots)))
    return Copy(copy_id, receipt_id, tuple(required_slots), False)


def mark_copy_complete(db, copy_id):
    db.execute('UPDATE copies SET complete = 1 WHERE copy_id = ?', (copy_id,))
