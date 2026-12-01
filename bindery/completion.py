import json
from dataclasses import asdict, dataclass

from bindery.copies import mark_copy_complete, read_copy
from bindery.sheet_use import Placement, list_placements
from station_http import conflict, identifier, json_text, missing


@dataclass(frozen=True)
class CompletedCopy:
    copy_id: str
    placements: tuple[Placement, ...]


def create_completion_schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS completions (
        copy_id TEXT PRIMARY KEY REFERENCES copies(copy_id),
        snapshot TEXT NOT NULL
    )''')


def finish_copy(db, copy_id):
    copy = read_copy(db, copy_id)
    if copy.complete:
        return read_completion(db, copy_id)
    placements = list_placements(db, copy_id)
    if {item.slot_id for item in placements} != set(copy.required_slots):
        raise conflict('incomplete_copy')

    result = CompletedCopy(copy_id, placements)
    db.execute('INSERT INTO completions VALUES (?, ?)', (copy_id, json_text(asdict(result))))
    mark_copy_complete(db, copy_id)
    return result


def read_completion(db, copy_id):
    row = db.execute('SELECT snapshot FROM completions WHERE copy_id = ?', (identifier(copy_id),)).fetchone()
    if row is None:
        raise missing('no_completion')
    snapshot = json.loads(row['snapshot'])
    return CompletedCopy(snapshot['copy_id'], tuple(Placement(**item) for item in snapshot['placements']))
