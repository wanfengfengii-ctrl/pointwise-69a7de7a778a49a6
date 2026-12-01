from dataclasses import asdict, dataclass

from layout.face_geometry import FacePlacement, normalize_face
from layout.fold_geometry import FoldLine, normalize_fold
from station_http import fields, integer


@dataclass(frozen=True)
class Impression:
    width: int
    height: int
    front: tuple[FacePlacement, ...]
    back: tuple[FacePlacement, ...]
    fold: FoldLine


def parse_impression(record):
    fields(record, 'width', 'height', 'front', 'back', 'fold')
    width, height = integer(record['width']), integer(record['height'])
    front = normalize_face(record['front'], width, height)
    back = normalize_face(record['back'], width, height)
    fold = normalize_fold(record['fold'], width, height)
    return Impression(width, height, front, back, fold)


def impression_to_record(impression):
    return asdict(impression)
