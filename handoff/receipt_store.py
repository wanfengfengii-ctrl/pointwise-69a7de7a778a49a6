import json
from dataclasses import dataclass

from handoff.payloads import DeliveryPayload, canonical_payload, parse_payload
from station_http import integer, missing


@dataclass(frozen=True)
class Receipt:
    receipt_id: int
    delivery: DeliveryPayload


def create_receipt_schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS receipts (
        receipt_id INTEGER PRIMARY KEY,
        order_id TEXT NOT NULL UNIQUE,
        version INTEGER NOT NULL,
        delivery TEXT NOT NULL
    )''')


def _from_row(row):
    return Receipt(row['receipt_id'], parse_payload(json.loads(row['delivery'])))


def find_receipt(db, order_id):
    row = db.execute('SELECT * FROM receipts WHERE order_id = ?', (order_id,)).fetchone()
    return _from_row(row) if row is not None else None


def insert_receipt(db, delivery):
    cursor = db.execute('INSERT INTO receipts (order_id, version, delivery) VALUES (?, ?, ?)',
                        (delivery.order_id, delivery.version, canonical_payload(delivery)))
    return Receipt(cursor.lastrowid, delivery)


def read_receipt(db, receipt_id):
    row = db.execute('SELECT * FROM receipts WHERE receipt_id = ?', (integer(receipt_id),)).fetchone()
    if row is None:
        raise missing('unknown_receipt')
    return _from_row(row)
