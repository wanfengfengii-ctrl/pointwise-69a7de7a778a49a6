import json

from bindery.releases import DEFAULT_POLICY, copy_record_ids, _find_release, _receipt
from handoff.recall_notices import canonical_notice, parse_recall_notice
from station_http import conflict, identifier, json_text, missing


def create_notice_schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS recall_notices (
        recall_id TEXT PRIMARY KEY,
        record_id INTEGER NOT NULL,
        notice TEXT NOT NULL,
        result TEXT
    )''')
    db.execute('''CREATE INDEX IF NOT EXISTS recall_notices_by_record
        ON recall_notices(record_id)''')
    db.execute('''CREATE TABLE IF NOT EXISTS recall_in_flight (
        recall_id TEXT NOT NULL,
        release_id TEXT NOT NULL,
        PRIMARY KEY(recall_id, release_id)
    )''')


def accept_notice(db, notice):
    row = db.execute('SELECT * FROM recall_notices WHERE recall_id = ?',
                     (notice.recall_id,)).fetchone()
    if row is not None:
        if parse_recall_notice(json.loads(row['notice'])) != notice:
            raise conflict('recall_conflict')
        return notice
    db.execute('INSERT INTO recall_notices (recall_id, record_id, notice) VALUES (?, ?, ?)',
               (notice.recall_id, notice.record_id, canonical_notice(notice)))
    # 对召回生效时尚在途的受影响册做固定快照，作为结案口径的凭据。
    in_flight = db.execute("SELECT * FROM releases WHERE state = 'taken'").fetchall()
    for release in in_flight:
        if notice.record_id in copy_record_ids(db, release['copy_id']):
            db.execute('INSERT INTO recall_in_flight VALUES (?, ?)',
                       (notice.recall_id, release['release_id']))
    return notice


def _affected_delivered(db, record_id):
    rows = db.execute("SELECT * FROM releases WHERE state = 'delivered' ORDER BY release_id")
    return [_receipt(row) for row in rows
            if record_id in copy_record_ids(db, row['copy_id'])]


def _build_closure(db, row, policy):
    record_id = row['record_id']
    linked = db.execute('SELECT release_id FROM recall_in_flight WHERE recall_id = ?',
                        (row['recall_id'],))
    returned = []
    still_open = False
    for item in linked:
        release = _find_release(db, item['release_id'])
        if release['state'] == 'taken':
            still_open = True
        elif release['state'] == 'returned':
            returned.append(_receipt(release))
    if still_open:
        return None
    returned.sort(key=lambda receipt: receipt['release_id'])
    closure = {'notice': json.loads(row['notice']), 'policy': policy,
               'delivered': _affected_delivered(db, record_id), 'returned': returned}
    # 受影响在途都已结清，封住该原件涉及的后续取册并固定结案件。
    db.execute('UPDATE recall_notices SET result = ? WHERE recall_id = ? AND result IS NULL',
               (json_text(closure), row['recall_id']))
    return closure


def read_notice(db, recall_id, policy=DEFAULT_POLICY):
    row = db.execute('SELECT * FROM recall_notices WHERE recall_id = ?',
                     (identifier(recall_id),)).fetchone()
    if row is None:
        raise missing('unknown_recall')
    if row['result'] is not None:
        return {'notice': json.loads(row['notice']), 'state': 'settled',
                'result': json.loads(row['result'])}
    closure = _build_closure(db, row, policy)
    if closure is None:
        return {'notice': json.loads(row['notice']), 'state': 'pending', 'result': None}
    return {'notice': json.loads(row['notice']), 'state': 'settled', 'result': closure}
