from dataclasses import dataclass

from station_http import fields, identifier, integer, invalid, sequence


BLANK_PAGE = 'BLANK'


@dataclass(frozen=True)
class FacePlacement:
    page: str
    rect: tuple[int, int, int, int]


def normalize_rect(value, width, height):
    numbers = sequence(value)
    if len(numbers) != 4:
        raise invalid()
    ax, ay, bx, by = (integer(number, 0) for number in numbers)
    x0, x1 = sorted((ax, bx))
    y0, y1 = sorted((ay, by))
    if x0 == x1 or y0 == y1 or x1 > width or y1 > height:
        raise invalid()
    return x0, y0, x1, y1


def _ordered(placements):
    return tuple(sorted(placements, key=lambda placement: (placement.rect, placement.page)))


def place_face(left_page, right_page, profile):
    return (FacePlacement(left_page, profile.left), FacePlacement(right_page, profile.right))


def normalize_face(value, width, height):
    entries = sequence(value)
    if len(entries) != 2:
        raise invalid()
    placements = []
    for entry in entries:
        fields(entry, 'page', 'rect')
        placements.append(FacePlacement(identifier(entry['page']),
                                        normalize_rect(entry['rect'], width, height)))
    return _ordered(placements)


def rotate_face(face, width, height):
    rotated = []
    for placement in face:
        x0, y0, x1, y1 = placement.rect
        rect = (width - x1, height - y1, width - x0, height - y0)
        rotated.append(FacePlacement(placement.page, rect))
    return _ordered(rotated)
