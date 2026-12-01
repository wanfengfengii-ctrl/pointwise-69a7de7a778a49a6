from dataclasses import asdict, dataclass

from editor.catalog_store import insert_edition_snapshot, load_edition_snapshot
from editor.paper_profiles import PaperProfile, read_profile, validate_profile
from editor.revisions import PageRevision, read_revision
from station_http import conflict, identifier, invalid, missing, sequence


@dataclass(frozen=True)
class Edition:
    edition_id: str
    profile: PaperProfile
    revisions: tuple[PageRevision, ...]


def _from_snapshot(snapshot):
    return Edition(snapshot['edition_id'], validate_profile(snapshot['profile']),
                   tuple(PageRevision(**revision) for revision in snapshot['revisions']))


def freeze_edition(db, edition_id, profile_id, revisions):
    identifier(edition_id)
    identifier(profile_id)
    revision_ids = tuple(identifier(ref) for ref in sequence(revisions))
    if not revision_ids:
        raise invalid()
    current = load_edition_snapshot(db, edition_id)
    if current is not None:
        edition = _from_snapshot(current)
        fixed_ids = tuple(revision.revision_id for revision in edition.revisions)
        if (profile_id, revision_ids) != (edition.profile.profile_id, fixed_ids):
            raise conflict('edition_conflict')
        return edition

    pages = tuple(read_revision(db, ref) for ref in revision_ids)
    edition = Edition(edition_id, read_profile(db, profile_id), pages)
    insert_edition_snapshot(db, edition_id, asdict(edition))
    return edition


def read_edition(db, edition_id):
    snapshot = load_edition_snapshot(db, identifier(edition_id))
    if snapshot is None:
        raise missing('unknown_edition')
    return _from_snapshot(snapshot)
