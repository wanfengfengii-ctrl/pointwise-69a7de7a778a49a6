from dataclasses import dataclass

from bindery.copies import create_copy, find_copy
from bindery.fitting import allowed_directions, choose_fitting
from handoff.receipt_store import read_receipt
from station_http import conflict, identifier, missing, sequence


@dataclass(frozen=True)
class Placement:
    copy_id: str
    slot_id: str
    paper_id: str
    direction: str


def create_placement_schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS placements (
        copy_id TEXT NOT NULL REFERENCES copies(copy_id),
        slot_id TEXT NOT NULL,
        paper_id TEXT NOT NULL UNIQUE,
        direction TEXT NOT NULL CHECK(direction IN ('normal', 'rotated')),
        PRIMARY KEY(copy_id, slot_id)
    )''')


def list_placements(db, copy_id):
    rows = db.execute('''SELECT * FROM placements WHERE copy_id = ?
        ORDER BY length(slot_id), slot_id''', (identifier(copy_id),))
    return tuple(Placement(**row) for row in rows)


def _occupied(db, paper_id):
    return db.execute('SELECT 1 FROM placements WHERE paper_id = ?', (paper_id,)).fetchone() is not None


def place_sheet(db, receipt_id, copy_id, slot_id, candidates, directions):
    identifier(copy_id)
    identifier(slot_id)
    paper_ids = tuple(dict.fromkeys(identifier(paper) for paper in sequence(candidates)))
    options = allowed_directions(directions)
    receipt = read_receipt(db, receipt_id)
    proof = receipt.delivery.proof
    slots = {slot.slot_id: slot for slot in proof.slots}
    if slot_id not in slots:
        raise missing('unknown_slot')

    copy = find_copy(db, copy_id)
    if copy is not None:
        if copy.receipt_id != receipt_id:
            raise conflict('copy_receipt_conflict')
        if copy.complete:
            raise conflict('copy_complete')
        if any(item.slot_id == slot_id for item in list_placements(db, copy_id)):
            raise conflict('slot_taken')

    sheets = {sheet.paper_id: sheet for sheet in receipt.delivery.sheets}
    available = []
    occupied = []
    for paper_id in paper_ids:
        if paper_id in sheets:
            destination = occupied if _occupied(db, paper_id) else available
            destination.append(sheets[paper_id])
    slot = slots[slot_id]
    choice = choose_fitting(slot, available, proof.width, proof.height, options)
    if choice is None:
        if choose_fitting(slot, occupied, proof.width, proof.height, options) is not None:
            raise conflict('paper_used')
        raise conflict('shortage')

    if copy is None:
        create_copy(db, copy_id, receipt_id, tuple(slots))
    db.execute('INSERT INTO placements VALUES (?, ?, ?, ?)',
               (copy_id, slot_id, choice.paper_id, choice.direction))
    return Placement(copy_id, slot_id, choice.paper_id, choice.direction)
