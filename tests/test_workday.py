import json
import unittest

from tests.workroom import StationTests


class WorkdayTests(StationTests):
    def test_correction_handoff(self):
        order = self.day_order()
        receipt = self.receive(order)
        self.press.stop()

        shortage = (409, {'error': 'shortage'})
        expected = {
            'X_both': shortage,
            'X_normal': shortage,
            'Y_normal': shortage,
            'F_both': shortage,
            'Z_normal': (200, {'copy_id': 'control', 'slot_id': 'S1', 'paper_id': 'Z', 'direction': 'normal'}),
            'Y_rotated': (200, {'copy_id': 'book', 'slot_id': 'S1', 'paper_id': 'Y', 'direction': 'rotated'}),
        }
        actual = {}
        for key, paper, copy_id, directions in [
            ('X_both', 'X', 'book', ['normal', 'rotated']),
            ('X_normal', 'X', 'book', ['normal']),
            ('Y_normal', 'Y', 'book', ['normal']),
            ('F_both', 'F', 'book', ['normal', 'rotated']),
            ('Z_normal', 'Z', 'control', ['normal']),
            ('Y_rotated', 'Y', 'book', ['rotated']),
        ]:
            actual[key] = self.place(receipt, copy_id, 'S1', [paper], directions)
            self.assertEqual(actual[key], expected[key], f'INCIDENT_SHEET_FIT: {key}')
            if expected[key] == shortage:
                self.assertEqual(self.bindery.request('/copies/book'), (404, {'error': 'unknown_copy'}))

        expected_inner = {'copy_id': 'book', 'slot_id': 'S2', 'paper_id': 'Q', 'direction': 'normal'}
        self.assertEqual(self.place(receipt, 'book', 'S2', ['Q'], ['normal', 'rotated']), (200, expected_inner))
        expected_copy = {'copy_id': 'book', 'placements': [
            {'copy_id': 'book', 'slot_id': 'S1', 'paper_id': 'Y', 'direction': 'rotated'},
            expected_inner,
        ]}
        self.assertEqual(self.ok(self.bindery, '/copies/book/finish', {}), expected_copy)
        self.restart_bindery()
        finished = self.ok(self.bindery, '/completions/book')
        self.assertEqual(finished, expected_copy)
        self.assertEqual(self.receive(order), receipt)

        print('POINTWISE_SCENARIO ' + json.dumps({
            'case_id': 'V6',
            'input': {'edition': order['edition_id'], 'correction': self.sample['correction'],
                      'paper_size': [200, 100], 'left': self.sample['left'], 'right': self.sample['right'],
                      'fold': self.sample['fold'], 'observations': self.sample['papers']},
            'expected': expected, 'actual': actual,
            'downstream_expected': expected_copy, 'downstream_actual': finished,
            'code_paths': ['layout/proofs.py', 'press/sheet_register.py', 'handoff/orders.py',
                           'handoff/intake.py', 'bindery/fitting.py', 'bindery/sheet_use.py',
                           'bindery/completion.py'],
            'oracle': '八页手排外张正面为 8、1，背面为 2、7。旋转互换两个矩形，中心折线保持。X 两面需要相反方向，Y 倒装相合，Z 正装相合。F 偏线。内张背面是勘误后的 4、5。',
        }, ensure_ascii=False, sort_keys=True))


if __name__ == '__main__':
    unittest.main()
