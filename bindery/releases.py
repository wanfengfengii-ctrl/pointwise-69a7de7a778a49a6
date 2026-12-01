import json

from bindery.copies import find_copy
from handoff.payloads import parse_payload
from handoff.receipt_store import read_receipt
from station_http import conflict, identifier, invalid, missing


TAKE = 'take'
DELIVER = 'deliver'
RETURN = 'return'
ACTIONS = (TAKE, DELIVER, RETURN)

RETURN_REQUIRED = 'return-required'
ALLOW_IN_FLIGHT = 'allow-in-flight'
DEFAULT_POLICY = ALLOW_IN_FLIGHT


def create_release_schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS releases (
        release_id TEXT PRIMARY KEY,
        copy_id TEXT NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('taken', 'delivered', 'returned'))
    )''')
    # 每册同时只准一次取册在途。
    db.execute('''CREATE UNIQUE INDEX IF NOT EXISTS release_in_flight
        ON releases(copy_id) WHERE state = 'taken' ''')


def _receipt(row):
    action = {'taken': TAKE, 'delivered': DELIVER, 'returned': RETURN}[row['state']]
    return {'release_id': row['release_id'], 'copy_id': row['copy_id'], 'action': action}


def copy_record_ids(db, copy_id):
    """装订实际用入该册的纸对应的实印记录号集合。"""
    row = db.execute('''SELECT r.delivery FROM receipts r
        JOIN copies c ON c.receipt_id = r.receipt_id WHERE c.copy_id = ?''',
                     (copy_id,)).fetchone()
    if row is None:
        return set()
    delivery = parse_payload(json.loads(row['delivery']))
    paper_records = {sheet.paper_id: sheet.record_id for sheet in delivery.sheets}
    placed = db.execute('SELECT paper_id FROM placements WHERE copy_id = ?', (copy_id,))
    return {paper_records[item['paper_id']] for item in placed if item['paper_id'] in paper_records}


def _blocking_record_ids(db):
    rows = db.execute('SELECT DISTINCT record_id FROM recall_notices')
    return {row['record_id'] for row in rows}


def _find_release(db, release_id):
    return db.execute('SELECT * FROM releases WHERE release_id = ?',
                      (identifier(release_id),)).fetchone()


def _is_controlled(db, copy_id):
    copy = find_copy(db, copy_id)
    if copy is None:
        raise missing('unknown_copy')
    receipt = read_receipt(db, copy.receipt_id)
    return receipt.delivery.recallable


def _take(db, release_id, copy_id):
    if not _is_controlled(db, copy_id):
        raise conflict('release_conflict')
    copy = find_copy(db, copy_id)
    if not copy.complete:
        raise conflict('incomplete_copy')
    if db.execute('SELECT 1 FROM releases WHERE copy_id = ? AND state = ?',
                  (copy_id, 'delivered')).fetchone() is not None:
        # 已经交出的册不可再取。
        raise conflict('release_conflict')
    if db.execute('SELECT 1 FROM releases WHERE copy_id = ? AND state = ?',
                  (copy_id, 'taken')).fetchone() is not None:
        # 每册同时只准一次取册在途。
        raise conflict('release_conflict')
    if copy_record_ids(db, copy_id) & _blocking_record_ids(db):
        # 装订台收单便禁止实际用了该纸的受控册再取，晚领的旧受控单也适用。
        raise conflict('recall_blocked')
    db.execute('INSERT INTO releases (release_id, copy_id, state) VALUES (?, ?, ?)',
               (release_id, copy_id, 'taken'))


def _finish_in_flight(db, row, action, policy):
    if action == DELIVER:
        if policy == RETURN_REQUIRED and copy_record_ids(db, row['copy_id']) & _blocking_record_ids(db):
            # return-required 口径下撤销实交资格，只能用该任次归还。
            raise conflict('recall_blocked')
        state = 'delivered'
    else:
        state = 'returned'
    db.execute('UPDATE releases SET state = ? WHERE release_id = ?', (state, row['release_id']))
    updated = _find_release(db, row['release_id'])
    return _receipt(updated)


def process_release_action(db, release_id, copy_id, action, policy=DEFAULT_POLICY):
    identifier(release_id)
    identifier(copy_id)
    if action not in ACTIONS:
        raise invalid()
    row = _find_release(db, release_id)
    if row is not None:
        if row['copy_id'] != copy_id:
            # 用该号指定另一册返回 409。
            raise conflict('release_conflict')
        if row['state'] == 'taken' and action != TAKE:
            return _finish_in_flight(db, row, action, policy)
        current_action = {'taken': TAKE, 'delivered': DELIVER, 'returned': RETURN}[row['state']]
        if action == current_action:
            # 重投当前状态对应的成功动作，领取该动作原执。
            return _receipt(row)
        if row['state'] != 'taken' and action == TAKE:
            # 终局后重投 take 领取取册原执（该任次一定成功取过册）。
            return {'release_id': row['release_id'], 'copy_id': row['copy_id'], 'action': TAKE}
        # 未办成的动作（如 deliver/return 择一的落选者）失格，不留下实作。
        raise conflict('release_conflict')
    if action != TAKE:
        raise missing('unknown_release')
    _take(db, release_id, copy_id)
    return _receipt(_find_release(db, release_id))


def read_release(db, release_id):
    row = _find_release(db, release_id)
    if row is None:
        raise missing('unknown_release')
    take = {'release_id': row['release_id'], 'copy_id': row['copy_id'], 'action': TAKE}
    terminal = None if row['state'] == 'taken' else _receipt(row)
    return {'release_id': row['release_id'], 'copy_id': row['copy_id'],
            'state': row['state'], 'take': take, 'terminal': terminal}
