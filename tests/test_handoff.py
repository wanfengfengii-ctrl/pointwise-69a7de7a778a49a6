from copy import deepcopy

from tests.workroom import StationTests


class HandoffTests(StationTests):
    def test_incomplete_delivery(self):
        order = self.day_order()
        old_proof = self.ok(self.press, '/proofs/E1')
        self.assertEqual(old_proof['edition_id'], 'E1')
        missing_back = deepcopy(order)
        del missing_back['delivery']['sheets'][0]['impression']['back']
        wrong_edition = deepcopy(order)
        wrong_edition['delivery']['proof'] = old_proof
        wrong_header = dict(order, order_id='Elsewhere')
        wrong_members = deepcopy(order)
        wrong_members['delivery']['members'].pop()
        for label, invalid_order in [('missing_back', missing_back), ('edition_binding', wrong_edition),
                                     ('order_binding', wrong_header), ('member_binding', wrong_members)]:
            with self.subTest(label=label):
                self.assertEqual(self.bindery.request('/receipts', invalid_order),
                                 (400, {'error': 'invalid_delivery'}))
                self.assertEqual(self.bindery.request('/receipts/1'), (404, {'error': 'unknown_receipt'}))
        receipt_id = self.receive(order)
        self.assertEqual(self.ok(self.bindery, f'/receipts/{receipt_id}')['delivery'], order['delivery'])

    def test_reclaim_receipt(self):
        order = self.day_order()
        receipt = self.receive(order)
        self.assertEqual(self.place(receipt, 'C', 'S1', ['Z'], ['normal'])[0], 200)
        prior = self.ok(self.bindery, '/copies/C')
        self.press.stop()
        replay = deepcopy(order)
        replay['delivery']['sheets'].reverse()
        replay['delivery']['sheets'][0]['impression']['front'].reverse()
        self.assertEqual(self.receive(replay), receipt)
        changed = deepcopy(order)
        changed['delivery']['sheets'][0]['impression']['front'][0]['page'] = 'r3'
        self.assertEqual(self.bindery.request('/receipts', changed), (409, {'error': 'receipt_conflict'}))
        self.restart_bindery()
        self.assertEqual(self.receive(order), receipt)
        self.assertEqual(self.ok(self.bindery, '/copies/C'), prior)
        self.assertEqual(self.ok(self.bindery, f'/receipts/{receipt}')['delivery'], order['delivery'])

    def test_empty_delivery(self):
        self.freeze('E1', self.register_pages(4))
        self.register_run()
        receipt = self.receive(self.issue(edition='E1'))
        self.press.stop()
        self.assertEqual(self.place(receipt, 'C', 'S1', ['P'], ['normal', 'rotated']),
                         (409, {'error': 'shortage'}))
        self.assertEqual(self.bindery.request('/copies/C'), (404, {'error': 'unknown_copy'}))
