from dataclasses import dataclass

from layout.face_geometry import BLANK_PAGE


@dataclass(frozen=True)
class Spread:
    slot_id: str
    front: tuple[str, str]
    back: tuple[str, str]


def impose_spreads(page_ids):
    pages = tuple(page_ids)
    pages += (BLANK_PAGE,) * (-len(pages) % 4)
    count = len(pages)
    spreads = []
    for index in range(count // 4):
        offset = 2 * index
        front = (pages[count - 1 - offset], pages[offset])
        back = (pages[offset + 1], pages[count - 2 - offset])
        spreads.append(Spread(f'S{index + 1}', front, back))
    return tuple(spreads)
