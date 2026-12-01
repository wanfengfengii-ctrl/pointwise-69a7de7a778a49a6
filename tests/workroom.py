import json
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

from bindery.service import serve_bindery
from press.service import serve_press


class Station:
    def __init__(self, factory, database):
        self.server = factory(database)
        port = self.server.server_address[1]
        self.url = f'http://127.0.0.1:{port}'
        self.opener = build_opener(ProxyHandler({}))
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       kwargs={'poll_interval': 0.02}, daemon=True)
        self.stopped = False

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *_):
        self.stop()

    def stop(self):
        if self.stopped:
            return
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        if self.thread.is_alive():
            raise RuntimeError('HTTP station did not stop')
        self.stopped = True

    def request(self, path, body=None):
        data = None if body is None else json.dumps(body).encode('utf-8')
        request = Request(self.url + path, data=data, headers={'Content-Type': 'application/json'})
        try:
            response = self.opener.open(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            return response.code, json.load(response)


class StationTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.press_db = root / 'press.sqlite'
        self.bindery_db = root / 'bindery.sqlite'
        self.press = self.enterContext(Station(serve_press, self.press_db))
        self.bindery = self.enterContext(Station(serve_bindery, self.bindery_db))
        path = Path(__file__).resolve().parents[1] / 'samples' / 'workday.json'
        self.sample = json.loads(path.read_text(encoding='utf-8'))

    def restart_press(self):
        self.press.stop()
        self.press = self.enterContext(Station(serve_press, self.press_db))

    def restart_bindery(self):
        self.bindery.stop()
        self.bindery = self.enterContext(Station(serve_bindery, self.bindery_db))

    def ok(self, station, path, body=None):
        status, result = station.request(path, body)
        self.assertEqual(status, 200, (path, result))
        return result

    def register_pages(self, count):
        revisions = []
        for page_id, revision_id, content in self.sample['pages'][:count]:
            self.ok(self.press, '/pages', {'page_id': page_id, 'name': content})
            self.ok(self.press, '/revisions', {'page_id': page_id, 'revision_id': revision_id,
                                               'content': content})
            revisions.append(revision_id)
        return revisions

    def correct_page(self, revisions):
        page_id, revision_id, content = self.sample['correction']
        self.ok(self.press, '/revisions', {'page_id': page_id, 'revision_id': revision_id,
                                           'content': content})
        return revisions[:3] + [revision_id] + revisions[4:]

    def freeze(self, edition_id, revisions, profile='exhibit'):
        return self.ok(self.press, '/editions', {'edition_id': edition_id, 'revisions': revisions,
                                                 'profile_id': profile})

    def register_run(self, batch='day', width=200, height=100):
        return self.ok(self.press, '/runs', {'batch_id': batch, 'width': width, 'height': height})

    def impression(self, front, back, fold=None):
        def face(page_ids):
            return [{'page': page, 'rect': self.sample[position].copy()}
                    for page, position in zip(page_ids, ('left', 'right'), strict=True)]

        return {'width': 200, 'height': 100, 'front': face(front), 'back': face(back),
                'fold': self.sample['fold'] if fold is None else fold}

    def sheet(self, paper_id, impression, source='E1', batch='day'):
        return {'batch_id': batch, 'paper_id': paper_id, 'source_edition': source,
                'impression': impression}

    def issue(self, order='O1', edition='E2', batch='day'):
        return self.ok(self.press, '/orders', {'order_id': order, 'edition_id': edition, 'batch_id': batch})

    def day_order(self):
        revisions = self.register_pages(8)
        self.freeze('E1', revisions)
        self.freeze('E2', self.correct_page(revisions))
        self.ok(self.press, '/runs', self.sample['batch'])
        for paper in self.sample['papers']:
            observed = self.impression(paper['front'], paper['back'], paper.get('fold'))
            self.ok(self.press, '/sheets', self.sheet(paper['paper_id'], observed, paper['source_edition']))
        return self.issue()

    def receive(self, order):
        return self.ok(self.bindery, '/receipts', order)['receipt_id']

    def place(self, receipt, copy, slot, candidates, directions):
        return self.bindery.request('/placements', {'receipt_id': receipt, 'copy_id': copy,
                                                    'slot_id': slot, 'candidates': candidates,
                                                    'directions': directions})
