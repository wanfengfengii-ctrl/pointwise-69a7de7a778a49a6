from dataclasses import dataclass

from editor.catalog_store import insert_revision_row, load_revision_row
from editor.pages import read_page
from layout.face_geometry import BLANK_PAGE
from station_http import conflict, identifier, invalid, missing


@dataclass(frozen=True)
class PageRevision:
    revision_id: str
    page_id: str
    content: str


def register_revision(db, page_id, revision_id, content):
    read_page(db, page_id)
    identifier(revision_id)
    if revision_id == BLANK_PAGE or not isinstance(content, str):
        raise invalid()
    revision = PageRevision(revision_id, page_id, content)
    current = load_revision_row(db, revision_id)
    if current is None:
        insert_revision_row(db, revision_id, page_id, content)
    elif PageRevision(**current) != revision:
        raise conflict('revision_conflict')
    return revision


def read_revision(db, revision_id):
    row = load_revision_row(db, identifier(revision_id))
    if row is None:
        raise missing('unknown_revision')
    return PageRevision(**row)
