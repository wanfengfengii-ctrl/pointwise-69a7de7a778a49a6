from dataclasses import dataclass

from layout.face_geometry import rotate_face
from layout.fold_geometry import rotate_fold
from station_http import invalid, sequence


NORMAL = 'normal'
ROTATED = 'rotated'


@dataclass(frozen=True)
class FittingChoice:
    paper_id: str
    direction: str


def allowed_directions(value):
    options = sequence(value)
    if not options or any(direction not in (NORMAL, ROTATED) for direction in options):
        raise invalid()
    return tuple(direction for direction in (NORMAL, ROTATED) if direction in options)


def matching_directions(slot, impression, width, height, directions=(NORMAL, ROTATED)):
    if (impression.width, impression.height) != (width, height):
        return ()
    target = (slot.front, slot.back, slot.fold)
    matches = []
    if NORMAL in directions and (impression.front, impression.back, impression.fold) == target:
        matches.append(NORMAL)
    if ROTATED in directions:
        turned = (rotate_face(impression.front, width, height),
                  rotate_face(impression.back, width, height),
                  rotate_fold(impression.fold, width, height))
        if turned == target:
            matches.append(ROTATED)
    return tuple(matches)


def choose_fitting(slot, sheets, width, height, directions):
    for sheet in sheets:
        matching = matching_directions(slot, sheet.impression, width, height, directions)
        if matching:
            return FittingChoice(sheet.paper_id, matching[0])
    return None
