from dataclasses import asdict

from editor.catalog_store import create_catalog_schema
from editor.editions import freeze_edition, read_edition
from editor.pages import read_page, register_page
from editor.paper_profiles import seed_profiles
from editor.revisions import read_revision, register_revision
from handoff.orders import create_order_schema, issue_order, order_to_record, read_order
from handoff.recall_notices import parse_recall_notice
from layout.proofs import create_proof_schema, get_or_create_proof
from press.recalls import create_recall_schema, create_recall, read_recall, settle_recall
from press.runs import create_run_schema, register_run
from press.sheet_register import create_sheet_schema, record_impression
from press.spoilage import create_spoilage_schema, mark_spoiled
from station_http import (JsonRequestHandler, LocalHTTPServer, StatusResponse, fields, invalid,
                          missing, run_station, transaction)


def initialize_press(database):
    with transaction(database) as db:
        create_catalog_schema(db)
        create_proof_schema(db)
        create_run_schema(db)
        create_sheet_schema(db)
        create_spoilage_schema(db)
        create_order_schema(db)
        create_recall_schema(db)
        seed_profiles(db)


class PressRequestHandler(JsonRequestHandler):
    def route(self, db, method, parts, body):
        match (method, *parts):
            case ('POST', 'pages'):
                fields(body, 'page_id', 'name')
                return asdict(register_page(db, body['page_id'], body['name']))
            case ('GET', 'pages', page_id):
                return asdict(read_page(db, page_id))
            case ('POST', 'revisions'):
                fields(body, 'page_id', 'revision_id', 'content')
                return asdict(register_revision(db, body['page_id'], body['revision_id'], body['content']))
            case ('GET', 'revisions', revision_id):
                return asdict(read_revision(db, revision_id))
            case ('POST', 'editions'):
                fields(body, 'edition_id', 'profile_id', 'revisions')
                return asdict(freeze_edition(db, body['edition_id'], body['profile_id'], body['revisions']))
            case ('GET', 'editions', edition_id):
                return asdict(read_edition(db, edition_id))
            case ('GET', 'proofs', edition_id):
                return asdict(get_or_create_proof(db, edition_id))
            case ('POST', 'runs'):
                fields(body, 'batch_id', 'width', 'height')
                return asdict(register_run(db, body['batch_id'], body['width'], body['height']))
            case ('POST', 'sheets'):
                fields(body, 'batch_id', 'paper_id', 'source_edition', 'impression')
                source = read_edition(db, body['source_edition'])
                return asdict(record_impression(db, body['batch_id'], body['paper_id'],
                                                source.edition_id, body['impression']))
            case ('POST', 'spoilage'):
                fields(body, 'batch_id', 'paper_id')
                sheet = mark_spoiled(db, body['batch_id'], body['paper_id'])
                return {'record_id': sheet.record_id, 'paper_id': sheet.paper_id,
                        'batch_id': sheet.batch_id, 'spoiled': True}
            case ('POST', 'orders'):
                fields(body, 'order_id', 'edition_id', 'batch_id')
                recallable = body.get('recallable', False)
                if not isinstance(recallable, bool):
                    raise invalid()
                order = issue_order(db, body['order_id'], body['edition_id'], body['batch_id'],
                                    recallable)
                return order_to_record(order)
            case ('GET', 'orders', order_id):
                return order_to_record(read_order(db, order_id))
            case ('POST', 'recalls'):
                notice = parse_recall_notice(body)
                return asdict(create_recall(db, notice))
            case ('GET', 'recalls', recall_id):
                view = read_recall(db, recall_id)
                return StatusResponse(202, view) if view['state'] == 'pending' else view
            case ('POST', 'recall-results'):
                return settle_recall(db, body)
        raise missing('unknown_route')


def serve_press(database, host='127.0.0.1', port=0):
    initialize_press(database)
    return LocalHTTPServer(host, port, database, PressRequestHandler)


if __name__ == '__main__':
    run_station(serve_press)
