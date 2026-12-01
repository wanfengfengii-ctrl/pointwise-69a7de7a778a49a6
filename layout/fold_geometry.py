from dataclasses import dataclass

from station_http import fields, integer, invalid, sequence


@dataclass(frozen=True)
class FoldLine:
    start: tuple[int, int]
    end: tuple[int, int]


def _point(value, width, height):
    point = sequence(value)
    if len(point) != 2:
        raise invalid()
    x, y = (integer(number, 0) for number in point)
    if x > width or y > height:
        raise invalid()
    return x, y


def normalize_fold(value, width, height):
    fields(value, 'start', 'end')
    start, end = sorted((_point(value['start'], width, height),
                         _point(value['end'], width, height)))
    if start == end:
        raise invalid()
    return FoldLine(start, end)


def rotate_fold(fold, width, height):
    start, end = sorted((width - x, height - y) for x, y in (fold.start, fold.end))
    return FoldLine(start, end)
