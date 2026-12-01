import json
import sqlite3
from contextlib import closing

from tests.workroom import StationTests


class EditionTests(StationTests):
    def test_proof(self):
        self.freeze('E1', self.register_pages(4))
        proof = self.ok(self.press, '/proofs/E1')
        self.assertEqual(proof, {
            'edition_id': 'E1', 'profile_id': 'exhibit', 'width': 200, 'height': 100,
            'slots': [{
                'slot_id': 'S1',
                'front': [{'page': 'r4', 'rect': [10, 20, 70, 80]},
                          {'page': 'r1', 'rect': [130, 20, 190, 80]}],
                'back': [{'page': 'r2', 'rect': [10, 20, 70, 80]},
                         {'page': 'r3', 'rect': [130, 20, 190, 80]}],
                'fold': {'start': [100, 0], 'end': [100, 100]},
            }],
        })

    def test_padding_order(self):
        self.freeze('E1', self.register_pages(3))
        slot, = self.ok(self.press, '/proofs/E1')['slots']
        self.assertEqual(slot['slot_id'], 'S1')
        self.assertEqual(slot['front'], [{'page': 'BLANK', 'rect': [10, 20, 70, 80]},
                                         {'page': 'r1', 'rect': [130, 20, 190, 80]}])
        self.assertEqual([entry['page'] for entry in slot['back']], ['r2', 'r3'])
        self.assertEqual(slot['fold'], {'start': [100, 0], 'end': [100, 100]})
        self.register_run()
        body = self.sheet('Blank', self.impression(['BLANK', 'r1'], ['r2', 'r3']))
        self.ok(self.press, '/sheets', body)
        receipt = self.receive(self.issue(edition='E1'))
        self.assertEqual(self.place(receipt, 'C', 'S1', ['Blank'], ['normal']),
                         (200, {'copy_id': 'C', 'slot_id': 'S1', 'paper_id': 'Blank', 'direction': 'normal'}))

    def test_correction(self):
        revisions = self.register_pages(4)
        old = self.freeze('E1', revisions)
        old_proof = self.ok(self.press, '/proofs/E1')
        new = self.freeze('E2', self.correct_page(revisions))
        self.assertEqual(self.ok(self.press, '/editions/E1'), old)
        self.assertEqual(self.ok(self.press, '/proofs/E1'), old_proof)
        self.assertEqual(self.ok(self.press, '/proofs/E2')['slots'][0]['front'][0]['page'], 'r4b')
        self.assertEqual(old['revisions'][3]['content'], '标本发现于 1932 年')
        self.assertEqual(new['revisions'][3]['content'], '标本发现于 1933 年')
        self.assertEqual(self.ok(self.press, '/revisions/r4'), old['revisions'][3])
        self.assertEqual(self.press.request('/revisions', {'page_id': 'p4', 'revision_id': 'r4',
                                                           'content': '异稿'}),
                         (409, {'error': 'revision_conflict'}))
        self.assertEqual(self.ok(self.press, '/revisions/r4'), old['revisions'][3])

    def test_bound_revision(self):
        revisions = self.register_pages(8)
        self.freeze('E1', revisions)
        self.freeze('E2', self.correct_page(revisions))
        old = self.ok(self.press, '/proofs/E1')['slots']
        new = self.ok(self.press, '/proofs/E2')['slots']
        self.assertEqual(old[0], new[0])
        self.assertEqual([item['page'] for item in old[1]['front']], ['r6', 'r3'])
        self.assertEqual([item['page'] for item in old[1]['back']], ['r4', 'r5'])
        self.assertEqual([item['page'] for item in new[1]['back']], ['r4b', 'r5'])

    def test_missing_page(self):
        self.freeze('E1', self.register_pages(4))
        old = self.ok(self.press, '/proofs/E1')
        self.assertEqual(self.press.request('/revisions', {'page_id': 'missing', 'revision_id': 'rx',
                                                           'content': '无页'}),
                         (404, {'error': 'unknown_page'}))
        request = {'edition_id': 'E2', 'profile_id': 'exhibit', 'revisions': ['r1', 'rx']}
        self.assertEqual(self.press.request('/editions', request), (404, {'error': 'unknown_revision'}))
        request['revisions'] = []
        self.assertEqual(self.press.request('/editions', request), (400, {'error': 'invalid_request'}))
        self.assertEqual(self.press.request('/proofs/E2'), (404, {'error': 'unknown_edition'}))
        self.assertEqual(self.ok(self.press, '/proofs/E1'), old)

    def test_unknown_profile(self):
        revisions = self.register_pages(4)
        self.freeze('E1', revisions)
        request = {'edition_id': 'E2', 'profile_id': 'unknown', 'revisions': revisions}
        self.assertEqual(self.press.request('/editions', request), (404, {'error': 'unknown_profile'}))
        self.assertEqual(self.press.request('/editions/E2'), (404, {'error': 'unknown_edition'}))
        self.assertEqual(self.ok(self.press, '/proofs/E1')['profile_id'], 'exhibit')

    def test_seed_repeat(self):
        revisions = self.register_pages(4)
        first = self.freeze('E1', revisions)
        self.freeze('E-late', revisions)
        proof = self.ok(self.press, '/proofs/E1')
        edited = dict(first['profile'], fold={'start': [97, 0], 'end': [97, 100]})
        self.press.stop()
        with closing(sqlite3.connect(self.press_db)) as db, db:
            db.execute('UPDATE paper_profiles SET snapshot = ? WHERE profile_id = ?',
                       (json.dumps(edited), 'exhibit'))
            db.execute('DELETE FROM paper_profiles WHERE profile_id = ?', ('offset',))
        self.restart_press()
        self.restart_press()
        self.assertEqual(self.freeze('E1', revisions), first)
        self.assertEqual(self.freeze('E2', revisions)['profile'], edited)
        self.assertEqual(self.freeze('E3', revisions, 'offset')['profile']['fold']['start'], [90, 0])
        self.assertEqual(self.ok(self.press, '/proofs/E1'), proof)
        self.assertEqual(self.ok(self.press, '/proofs/E-late')['slots'][0]['fold']['start'], [100, 0])
        self.assertEqual(self.ok(self.press, '/proofs/E2')['slots'][0]['fold']['start'], [97, 0])
        invalid = {'edition_id': 'E4', 'profile_id': 'exhibit', 'revisions': ['rx']}
        self.assertEqual(self.press.request('/editions', invalid), (404, {'error': 'unknown_revision'}))
        self.assertEqual(self.press.request('/editions/E4'), (404, {'error': 'unknown_edition'}))
