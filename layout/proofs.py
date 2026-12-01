import json
from dataclasses import asdict, dataclass

from editor.editions import read_edition
from layout.face_geometry import FacePlacement, normalize_face, place_face
from layout.fold_geometry import FoldLine, normalize_fold
from layout.spreads import impose_spreads
from station_http import fields, identifier, integer, invalid, json_text, sequence


@dataclass(frozen=True)
class SlotProof:
    slot_id: str
    front: tuple[FacePlacement, ...]
    back: tuple[FacePlacement, ...]
    fold: FoldLine


@dataclass(frozen=True)
class Proof:
    edition_id: str
    profile_id: str
    width: int
    height: int
    slots: tuple[SlotProof, ...]


def create_proof_schema(db):
    db.execute('''CREATE TABLE IF NOT EXISTS proofs (
        edition_id TEXT PRIMARY KEY REFERENCES editions(edition_id),
        snapshot TEXT NOT NULL
    )''')


def proof_from_record(value):
    fields(value, 'edition_id', 'profile_id', 'width', 'height', 'slots')
    edition_id = identifier(value['edition_id'])
    profile_id = identifier(value['profile_id'])
    width, height = integer(value['width']), integer(value['height'])
    entries = sequence(value['slots'])
    if not entries:
        raise invalid()
    slots = []
    for index, entry in enumerate(entries, start=1):
        fields(entry, 'slot_id', 'front', 'back', 'fold')
        if entry['slot_id'] != f'S{index}':
            raise invalid()
        front = normalize_face(entry['front'], width, height)
        back = normalize_face(entry['back'], width, height)
        fold = normalize_fold(entry['fold'], width, height)
        left, right = (placement.rect for placement in front)
        if left[2] > right[0] or (left, right) != tuple(placement.rect for placement in back):
            raise invalid()
        if slots and ((left, right), fold) != (tuple(p.rect for p in slots[0].front), slots[0].fold):
            raise invalid()
        slots.append(SlotProof(entry['slot_id'], front, back, fold))
    return Proof(edition_id, profile_id, width, height, tuple(slots))


def get_or_create_proof(db, edition_id):
    identifier(edition_id)
    row = db.execute('SELECT snapshot FROM proofs WHERE edition_id = ?', (edition_id,)).fetchone()
    if row is not None:
        return proof_from_record(json.loads(row['snapshot']))

    edition = read_edition(db, edition_id)
    profile = edition.profile
    slots = []
    for spread in impose_spreads(revision.revision_id for revision in edition.revisions):
        front = place_face(*spread.front, profile)
        back = place_face(*spread.back, profile)
        slots.append(SlotProof(spread.slot_id, front, back, profile.fold))
    proof = Proof(edition_id, profile.profile_id, profile.width, profile.height, tuple(slots))
    db.execute('INSERT INTO proofs VALUES (?, ?)', (edition_id, json_text(asdict(proof))))
    return proof
