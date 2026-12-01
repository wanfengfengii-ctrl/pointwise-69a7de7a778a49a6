from dataclasses import asdict

from bindery.completion import create_completion_schema, finish_copy, read_completion
from bindery.copies import create_copy_schema, read_copy
from bindery.recall_notices import accept_notice, create_notice_schema, read_notice
from bindery.releases import DEFAULT_POLICY, create_release_schema, process_release_action, read_release
from bindery.sheet_use import create_placement_schema, list_placements, place_sheet
from handoff.intake import receive_order
from handoff.payloads import delivery_to_record
from handoff.recall_notices import parse_recall_notice
from handoff.receipt_store import create_receipt_schema, read_receipt
from station_http import (JsonRequestHandler, LocalHTTPServer, StatusResponse, fields, invalid,
                          missing, run_station, transaction)


def initialize_bindery(database, policy=DEFAULT_POLICY):
    with transaction(database) as db:
        create_receipt_schema(db)
        create_copy_schema(db)
        create_placement_schema(db)
        create_completion_schema(db)
        create_release_schema(db)
        create_notice_schema(db)


class BinderyRequestHandler(JsonRequestHandler):
    def route(self, db, method, parts, body):
        match (method, *parts):
            case ('POST', 'receipts'):
                return {'receipt_id': receive_order(db, body).receipt_id}
            case ('GET', 'receipts', raw_id):
                try:
                    receipt_id = int(raw_id)
                except ValueError as error:
                    raise invalid() from error
                receipt = read_receipt(db, receipt_id)
                return {'receipt_id': receipt.receipt_id,
                        'delivery': delivery_to_record(receipt.delivery)}
            case ('POST', 'placements'):
                fields(body, 'receipt_id', 'copy_id', 'slot_id', 'candidates', 'directions')
                return asdict(place_sheet(db, body['receipt_id'], body['copy_id'], body['slot_id'],
                                          body['candidates'], body['directions']))
            case ('GET', 'copies', copy_id):
                copy = asdict(read_copy(db, copy_id))
                copy['placements'] = [asdict(item) for item in list_placements(db, copy_id)]
                return copy
            case ('POST', 'copies', copy_id, 'finish'):
                return asdict(finish_copy(db, copy_id))
            case ('GET', 'completions', copy_id):
                return asdict(read_completion(db, copy_id))
            case ('POST', 'releases'):
                fields(body, 'release_id', 'copy_id', 'action')
                return process_release_action(db, body['release_id'], body['copy_id'],
                                              body['action'], self.server.policy)
            case ('GET', 'releases', release_id):
                return read_release(db, release_id)
            case ('POST', 'recall-notices'):
                return asdict(accept_notice(db, parse_recall_notice(body)))
            case ('GET', 'recalls', recall_id):
                view = read_notice(db, recall_id, self.server.policy)
                return StatusResponse(202, view) if view['state'] == 'pending' else view
        raise missing('unknown_route')


class BinderyServer(LocalHTTPServer):
    def __init__(self, host, port, database, handler, policy=DEFAULT_POLICY):
        self.policy = policy
        super().__init__(host, port, database, handler)


def serve_bindery(database, host='127.0.0.1', port=0, policy=DEFAULT_POLICY):
    initialize_bindery(database, policy)
    return BinderyServer(host, port, database, BinderyRequestHandler, policy)


if __name__ == '__main__':
    run_station(serve_bindery)
