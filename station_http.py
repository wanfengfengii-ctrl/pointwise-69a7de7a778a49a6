import json
import re
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


@dataclass(frozen=True)
class StatusResponse:
    """A successful business reply whose HTTP status is not 200 (e.g. 202)."""
    status: int
    value: object


class BusinessError(Exception):
    def __init__(self, status, code):
        super().__init__(code)
        self.status = status
        self.code = code


def invalid(code='invalid_request'):
    return BusinessError(400, code)


def missing(code):
    return BusinessError(404, code)


def conflict(code):
    return BusinessError(409, code)


def fields(value, *required):
    if not isinstance(value, dict) or not value.keys() >= set(required):
        raise invalid()
    return value


def identifier(value):
    if not isinstance(value, str) or re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,63}', value) is None:
        raise invalid()
    return value


def integer(value, minimum=1):
    if type(value) is not int or value < minimum:
        raise invalid()
    return value


def sequence(value):
    if not isinstance(value, (list, tuple)):
        raise invalid()
    return tuple(value)


def json_text(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(',', ':'))


@contextmanager
def transaction(path):
    db = sqlite3.connect(path, timeout=5, isolation_level=None)
    db.row_factory = sqlite3.Row
    try:
        db.execute('PRAGMA foreign_keys = ON')
        with db:
            db.execute('BEGIN IMMEDIATE')
            yield db
    finally:
        db.close()


class LocalHTTPServer(ThreadingHTTPServer):
    def __init__(self, host, port, database, handler):
        self.database = database
        super().__init__((host, port), handler)


class JsonRequestHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self._dispatch('GET')

    def do_POST(self):
        self._dispatch('POST')

    def _body(self):
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if length < 0:
                raise ValueError('negative content length')
            body = self.rfile.read(length)
            return fields(json.loads(body.decode('utf-8')) if length else {})
        except ValueError as error:
            raise invalid() from error

    def _dispatch(self, method):
        path = self.path.partition('?')[0]
        parts = tuple(path.removeprefix('/').split('/'))
        try:
            body = self._body() if method == 'POST' else {}
            with transaction(self.server.database) as db:
                result = self.route(db, method, parts, body)
            if isinstance(result, StatusResponse):
                self._send_json(result.status, result.value)
            else:
                self._send_json(200, result)
        except BusinessError as error:
            self._send_json(error.status, {'error': error.code})

    def _send_json(self, status, value):
        data = json_text(value).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_request(self, code='-', size='-'):
        if str(code).startswith('5'):
            super().log_request(code, size)


def run_station(factory):
    from argparse import ArgumentParser

    parser = ArgumentParser()
    parser.add_argument('database')
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, required=True)
    args = parser.parse_args()
    with factory(args.database, args.host, args.port) as server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return
