import json
from dataclasses import dataclass

from handoff.batch_selection import select_batch_members
from handoff.payloads import (DeliveryPayload, build_payload, canonical_payload, delivery_to_record,
                              parse_payload)
from layout.proofs import get_or_create_proof
from station_http import conflict, identifier, missing


@dataclass(frozen=True)
class BindingOrder:
    order_id: str
    version: int
    edition_id: str
    batch_id: str
    delivery: DeliveryPayload


def order_to_record(order):
    record = {'order_id': order.order_id, 'version': order.version,
              'edition_id': order.edition_id, 'batch_id': order.batch_id,
              'delivery': delivery_to_record(order.delivery)}
    return record


def create_order_schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS binding_orders (
        order_id TEXT PRIMARY KEY,
        edition_id TEXT NOT NULL REFERENCES editions(edition_id),
        batch_id TEXT NOT NULL REFERENCES print_runs(batch_id),
        delivery TEXT NOT NULL
    )''')


def _from_delivery(delivery):
    return BindingOrder(delivery.order_id, delivery.version, delivery.edition_id,
                        delivery.batch_id, delivery)


def _find_order(db, order_id):
    row = db.execute('SELECT delivery FROM binding_orders WHERE order_id = ?', (order_id,)).fetchone()
    return _from_delivery(parse_payload(json.loads(row['delivery']))) if row is not None else None


def issue_order(db, order_id, edition_id, batch_id, recallable=False):
    identifier(order_id)
    identifier(edition_id)
    identifier(batch_id)
    current = _find_order(db, order_id)
    if current is not None:
        if (current.edition_id, current.batch_id, current.delivery.recallable) != \
                (edition_id, batch_id, bool(recallable)):
            raise conflict('order_conflict')
        return current

    sheets = select_batch_members(db, batch_id)
    proof = get_or_create_proof(db, edition_id)
    delivery = build_payload(order_id, batch_id, proof, sheets, recallable)
    db.execute('INSERT INTO binding_orders VALUES (?, ?, ?, ?)',
               (order_id, edition_id, batch_id, canonical_payload(delivery)))
    return _from_delivery(delivery)


def read_order(db, order_id):
    order = _find_order(db, identifier(order_id))
    if order is None:
        raise missing('unknown_order')
    return order
