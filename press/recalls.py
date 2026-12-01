import json
import sqlite3

from handoff.recall_notices import canonical_notice, parse_recall_notice
from press.sheet_register import read_sheet
from station_http import conflict, fields, identifier, invalid, json_text, missing


def create_recall_schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS recall_orders (
        recall_id TEXT PRIMARY KEY,
        record_id INTEGER NOT NULL UNIQUE,
        notice TEXT NOT NULL,
        result TEXT
    )''')


def _row_to_notice(row):
    return parse_recall_notice(json.loads(row['notice']))


def create_recall(db, notice):
    # 三项实印身份须对应印务台账上的同一完整实印（已标废的实印也可召回）。
    sheet = read_sheet(db, notice.paper_id)
    if sheet.impression is None or sheet.batch_id != notice.batch_id \
            or sheet.record_id != notice.record_id:
        raise conflict('recall_conflict')

    same_id = db.execute('SELECT * FROM recall_orders WHERE recall_id = ?',
                         (notice.recall_id,)).fetchone()
    if same_id is not None:
        existing = _row_to_notice(same_id)
        if existing != notice:
            raise conflict('recall_conflict')
        return existing
    try:
        db.execute('INSERT INTO recall_orders (recall_id, record_id, notice) VALUES (?, ?, ?)',
                   (notice.recall_id, notice.record_id, canonical_notice(notice)))
    except sqlite3.IntegrityError as error:
        # 每份实印只立一单。
        raise conflict('recall_conflict') from error
    return notice


def _view(row):
    if row['result'] is None:
        return {'notice': json.loads(row['notice']), 'state': 'pending', 'result': None}
    return {'notice': json.loads(row['notice']), 'state': 'settled',
            'result': json.loads(row['result'])}


def read_recall(db, recall_id):
    row = db.execute('SELECT * FROM recall_orders WHERE recall_id = ?',
                     (identifier(recall_id),)).fetchone()
    if row is None:
        raise missing('unknown_recall')
    return _view(row)


def _closure_from_body(body):
    fields(body, 'notice', 'policy', 'delivered', 'returned')
    notice = parse_recall_notice(body['notice'])
    if not isinstance(body['policy'], str) or not body['policy']:
        raise invalid()
    for key in ('delivered', 'returned'):
        items = body[key]
        if not isinstance(items, list):
            raise invalid()
        for item in items:
            fields(item, 'release_id', 'copy_id', 'action')
            if item['action'] not in ('deliver', 'return'):
                raise invalid()
    return notice, body


def settle_recall(db, body):
    notice, closure = _closure_from_body(body)
    row = db.execute('SELECT * FROM recall_orders WHERE recall_id = ?',
                     (notice.recall_id,)).fetchone()
    if row is None:
        raise missing('unknown_recall')
    # 只有对应印务的原召回及原实印才可入账。
    original = _row_to_notice(row)
    if original != notice:
        raise conflict('recall_conflict')
    snapshot = json_text(closure)
    if row['result'] is not None:
        if row['result'] != snapshot:
            raise conflict('recall_conflict')
        return json.loads(row['result'])
    db.execute('UPDATE recall_orders SET result = ? WHERE recall_id = ?',
               (snapshot, notice.recall_id))
    return closure
