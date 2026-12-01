from dataclasses import asdict

from bindery.completion import create_completion_schema, finish_copy, read_completion
from bindery.copies import create_copy_schema, read_copy
from bindery.sheet_use import create_placement_schema, list_placements, place_sheet
from handoff.intake import receive_order
from handoff.receipt_store import create_receipt_schema, read_receipt
from station_http import JsonRequestHandler, LocalHTTPServer, fields, invalid, missing, run_station, transaction


def initialize_bindery(database):
    with transaction(database) as db:
        create_receipt_schema(db)
        create_copy_schema(db)
        create_placement_schema(db)
        create_completion_schema(db)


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
                return asdict(read_receipt(db, receipt_id))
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
        raise missing('unknown_route')


def serve_bindery(database, host='127.0.0.1', port=0):
    initialize_bindery(database)
    return LocalHTTPServer(host, port, database, BinderyRequestHandler)


if __name__ == '__main__':
    run_station(serve_bindery)
