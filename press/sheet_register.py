import json
from dataclasses import dataclass

from press.impressions import Impression, impression_to_record, parse_impression
from press.runs import read_run
from station_http import conflict, identifier, invalid, json_text, missing


@dataclass(frozen=True)
class RegisteredSheet:
    record_id: int
    paper_id: str
    batch_id: str
    source_edition: str | None
    impression: Impression | None


def create_sheet_schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS registered_sheets (
        record_id INTEGER PRIMARY KEY,
        paper_id TEXT NOT NULL UNIQUE,
        batch_id TEXT NOT NULL REFERENCES print_runs(batch_id),
        source_edition TEXT REFERENCES editions(edition_id),
        impression TEXT,
        CHECK ((source_edition IS NULL) = (impression IS NULL))
    )''')
    db.execute('''CREATE INDEX IF NOT EXISTS sheets_by_batch
        ON registered_sheets(batch_id, paper_id)''')


def _from_row(row):
    evidence = row['impression']
    impression = parse_impression(json.loads(evidence)) if evidence is not None else None
    return RegisteredSheet(row['record_id'], row['paper_id'], row['batch_id'],
                           row['source_edition'], impression)


def register_sheet_identity(db, batch_id, paper_id):
    read_run(db, batch_id)
    identifier(paper_id)
    db.execute('''INSERT INTO registered_sheets (paper_id, batch_id) VALUES (?, ?)
        ON CONFLICT(paper_id) DO NOTHING''', (paper_id, batch_id))
    sheet = read_sheet(db, paper_id)
    if sheet.batch_id != batch_id:
        raise conflict('sheet_conflict')
    return sheet


def record_impression(db, batch_id, paper_id, source_edition, record):
    identifier(source_edition)
    run = read_run(db, batch_id)
    impression = parse_impression(record)
    if (impression.width, impression.height) != (run.width, run.height):
        raise invalid()
    sheet = register_sheet_identity(db, batch_id, paper_id)
    if sheet.impression is not None:
        if (sheet.source_edition, sheet.impression) != (source_edition, impression):
            raise conflict('sheet_conflict')
        return sheet

    db.execute('''UPDATE registered_sheets SET source_edition = ?, impression = ?
        WHERE record_id = ?''', (source_edition, json_text(impression_to_record(impression)), sheet.record_id))
    return RegisteredSheet(sheet.record_id, paper_id, batch_id, source_edition, impression)


def read_sheet(db, paper_id):
    row = db.execute('SELECT * FROM registered_sheets WHERE paper_id = ?', (identifier(paper_id),)).fetchone()
    if row is None:
        raise missing('unknown_paper')
    return _from_row(row)


def list_batch_sheets(db, batch_id):
    rows = db.execute('''SELECT * FROM registered_sheets
        WHERE batch_id = ? ORDER BY paper_id''', (identifier(batch_id),))
    return tuple(_from_row(row) for row in rows)
