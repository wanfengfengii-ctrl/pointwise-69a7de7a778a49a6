from handoff.payloads import canonical_payload, parse_payload
from handoff.receipt_store import find_receipt, insert_receipt
from station_http import BusinessError, conflict, fields, identifier, integer, invalid


def receive_order(db, envelope):
    try:
        fields(envelope, 'order_id', 'version', 'edition_id', 'batch_id', 'delivery')
        header = (identifier(envelope['order_id']), integer(envelope['version']),
                  identifier(envelope['edition_id']), identifier(envelope['batch_id']))
        delivery = parse_payload(envelope['delivery'])
    except BusinessError as error:
        raise invalid('invalid_delivery') from error
    if header != (delivery.order_id, delivery.version, delivery.edition_id, delivery.batch_id):
        raise invalid('invalid_delivery')

    current = find_receipt(db, delivery.order_id)
    if current is None:
        return insert_receipt(db, delivery)
    if canonical_payload(current.delivery) != canonical_payload(delivery):
        raise conflict('receipt_conflict')
    return current
