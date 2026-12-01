from dataclasses import dataclass

from editor.catalog_store import insert_page_row, load_page_row
from station_http import conflict, identifier, invalid, missing


@dataclass(frozen=True)
class Page:
    page_id: str
    name: str


def register_page(db, page_id, name):
    identifier(page_id)
    if not isinstance(name, str) or not name.strip():
        raise invalid()
    current = load_page_row(db, page_id)
    page = Page(page_id, name)
    if current is None:
        insert_page_row(db, page_id, name)
    elif Page(**current) != page:
        raise conflict('page_conflict')
    return page


def read_page(db, page_id):
    row = load_page_row(db, identifier(page_id))
    if row is None:
        raise missing('unknown_page')
    return Page(**row)
