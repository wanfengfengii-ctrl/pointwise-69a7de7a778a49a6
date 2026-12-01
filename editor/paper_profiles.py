import json
from dataclasses import asdict, dataclass
from pathlib import Path

from editor.catalog_store import insert_profile_default, load_profile_row
from layout.face_geometry import normalize_rect
from layout.fold_geometry import FoldLine, normalize_fold
from station_http import fields, identifier, integer, invalid, missing


@dataclass(frozen=True)
class PaperProfile:
    profile_id: str
    width: int
    height: int
    left: tuple[int, int, int, int]
    right: tuple[int, int, int, int]
    fold: FoldLine


def validate_profile(value):
    fields(value, 'profile_id', 'width', 'height', 'left', 'right', 'fold')
    width, height = integer(value['width']), integer(value['height'])
    left = normalize_rect(value['left'], width, height)
    right = normalize_rect(value['right'], width, height)
    if left[2] > right[0]:
        raise invalid()
    return PaperProfile(identifier(value['profile_id']), width, height, left, right,
                        normalize_fold(value['fold'], width, height))


def read_profile(db, profile_id):
    profile = load_profile_row(db, identifier(profile_id))
    if profile is None:
        raise missing('unknown_profile')
    if profile.get('profile_id') != profile_id:
        raise invalid()
    return validate_profile(profile)


def seed_profiles(db):
    path = Path(__file__).resolve().parents[1] / 'samples' / 'profiles.json'
    for entry in json.loads(path.read_text(encoding='utf-8')):
        profile = validate_profile(entry)
        insert_profile_default(db, profile.profile_id, asdict(profile))
