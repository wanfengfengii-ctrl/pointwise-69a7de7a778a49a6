from dataclasses import asdict, dataclass

from layout.proofs import Proof, proof_from_record
from press.impressions import Impression, parse_impression
from station_http import fields, identifier, integer, invalid, json_text, sequence


DELIVERY_VERSION = 1


@dataclass(frozen=True)
class DeliveredSheet:
    record_id: int
    paper_id: str
    batch_id: str
    source_edition: str
    impression: Impression


@dataclass(frozen=True)
class DeliveryPayload:
    order_id: str
    version: int
    edition_id: str
    batch_id: str
    proof: Proof
    members: tuple[str, ...]
    sheets: tuple[DeliveredSheet, ...]
    recallable: bool = False


def build_payload(order_id, batch_id, proof, sheets, recallable=False):
    evidence = []
    for sheet in sheets:
        if sheet.batch_id != batch_id or sheet.impression is None or sheet.source_edition is None:
            raise invalid('invalid_delivery')
        evidence.append(DeliveredSheet(sheet.record_id, sheet.paper_id, sheet.batch_id,
                                       sheet.source_edition, sheet.impression))
    return DeliveryPayload(order_id, DELIVERY_VERSION, proof.edition_id, batch_id, proof,
                           tuple(sheet.paper_id for sheet in evidence), tuple(evidence),
                           bool(recallable))


def delivery_to_record(payload):
    record = asdict(payload)
    if not payload.recallable:
        record.pop('recallable')
    return record


def parse_payload(value):
    fields(value, 'order_id', 'version', 'edition_id', 'batch_id', 'proof', 'members', 'sheets')
    order_id = identifier(value['order_id'])
    version = integer(value['version'])
    edition_id = identifier(value['edition_id'])
    batch_id = identifier(value['batch_id'])
    proof = proof_from_record(value['proof'])
    if version != DELIVERY_VERSION or proof.edition_id != edition_id:
        raise invalid('invalid_delivery')

    members = tuple(identifier(paper_id) for paper_id in sequence(value['members']))
    sheets = {}
    record_ids = set()
    paper_sizes = set()
    for entry in sequence(value['sheets']):
        fields(entry, 'paper_id', 'record_id', 'batch_id', 'source_edition', 'impression')
        paper_id = identifier(entry['paper_id'])
        record_id = integer(entry['record_id'])
        if entry['batch_id'] != batch_id or paper_id in sheets or record_id in record_ids:
            raise invalid('invalid_delivery')
        impression = parse_impression(entry['impression'])
        source = identifier(entry['source_edition'])
        sheets[paper_id] = DeliveredSheet(record_id, paper_id, batch_id, source, impression)
        record_ids.add(record_id)
        paper_sizes.add((impression.width, impression.height))
    if len(set(members)) != len(members) or set(members) != sheets.keys() or len(paper_sizes) > 1:
        raise invalid('invalid_delivery')
    if 'recallable' in value and not isinstance(value['recallable'], bool):
        raise invalid('invalid_delivery')
    recallable = value.get('recallable', False)
    return DeliveryPayload(order_id, version, edition_id, batch_id, proof, members,
                           tuple(sheets[paper_id] for paper_id in members), recallable)


def canonical_payload(payload):
    return json_text(delivery_to_record(payload))
