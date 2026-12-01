from copy import deepcopy

from tests.workroom import StationTests


class PressTests(StationTests):
    def prepare_run(self):
        self.freeze('E1', self.register_pages(4))
        self.register_run()
        return self.impression(['r4', 'r1'], ['r2', 'r3'])

    def test_conflicting_impression(self):
        body = self.sheet('P', self.prepare_run())
        original = self.ok(self.press, '/sheets', body)
        changed = self.sheet('P', self.impression(['r4', 'r1'], ['r3', 'r2']))
        self.assertEqual(self.press.request('/sheets', changed), (409, {'error': 'sheet_conflict'}))
        self.register_run('other')
        self.assertEqual(self.press.request('/sheets', dict(body, batch_id='other')),
                         (409, {'error': 'sheet_conflict'}))
        delivery = self.issue(edition='E1')['delivery']
        self.assertEqual(delivery['members'], ['P'])
        self.assertEqual(delivery['sheets'], [original])
        self.assertEqual(delivery['sheets'][0]['impression']['back'], [
            {'page': 'r2', 'rect': [10, 20, 70, 80]}, {'page': 'r3', 'rect': [130, 20, 190, 80]},
        ])
        self.assertEqual(self.issue(order='Other', edition='E1', batch='other')['delivery']['members'], [])

    def test_identical_retry(self):
        body = self.sheet('P', self.prepare_run())
        original = self.ok(self.press, '/sheets', body)
        reordered = deepcopy(body)
        actual = reordered['impression']
        actual['front'].reverse()
        actual['back'].reverse()
        for entry in actual['front']:
            x0, y0, x1, y1 = entry['rect']
            entry['rect'] = [x1, y1, x0, y0]
        fold = actual['fold']
        fold['start'], fold['end'] = fold['end'], fold['start']
        self.assertEqual(self.ok(self.press, '/sheets', reordered), original)
        self.assertEqual(self.issue(edition='E1')['delivery']['sheets'], [original])

    def test_spoiled_before_issue(self):
        impression = self.prepare_run()
        original = self.ok(self.press, '/sheets', self.sheet('P', impression))
        self.ok(self.press, '/sheets', self.sheet('Q', impression))
        spoil = self.ok(self.press, '/spoilage', {'batch_id': 'day', 'paper_id': 'P'})
        self.assertEqual(spoil, {'record_id': original['record_id'], 'paper_id': 'P',
                                 'batch_id': 'day', 'spoiled': True})
        self.ok(self.press, '/spoilage', {'batch_id': 'day', 'paper_id': 'Waste'})
        self.assertEqual(self.ok(self.press, '/sheets', self.sheet('P', impression)), original)
        incomplete = deepcopy(impression)
        del incomplete['back']
        self.assertEqual(self.press.request('/sheets', self.sheet('Partial', incomplete)),
                         (400, {'error': 'invalid_request'}))
        self.assertEqual(self.issue(edition='E1')['delivery']['members'], ['Q'])

    def test_fixed_manifest(self):
        impression = self.prepare_run()
        original = self.ok(self.press, '/sheets', self.sheet('P', impression))
        issued = self.issue(edition='E1')
        self.ok(self.press, '/sheets', self.sheet('Q', impression))
        self.ok(self.press, '/spoilage', {'batch_id': 'day', 'paper_id': 'P'})
        self.restart_press()
        self.assertEqual(self.ok(self.press, '/orders/O1'), issued)
        self.assertEqual(self.issue(edition='E1')['delivery']['sheets'], [original])
        self.assertEqual(self.issue(order='O2', edition='E1')['delivery']['members'], ['Q'])

    def test_pose_evidence(self):
        order = self.day_order()
        facts = {sheet['paper_id']: sheet for sheet in order['delivery']['sheets']}
        x, z = facts['X'], facts['Z']
        self.assertEqual(x['source_edition'], z['source_edition'])
        self.assertEqual(x['impression']['front'], z['impression']['front'])
        self.assertEqual([item['page'] for item in x['impression']['back']], ['r7', 'r2'])
        self.assertEqual([item['page'] for item in z['impression']['back']], ['r2', 'r7'])
        self.assertEqual(x['impression']['back'][0]['rect'], [10, 20, 70, 80])
        self.assertEqual(facts['Y']['impression']['fold'], {'start': [100, 0], 'end': [100, 100]})
        self.assertNotEqual(x['record_id'], z['record_id'])

    def test_unknown_order_inputs(self):
        self.prepare_run()
        body = {'order_id': 'O1', 'edition_id': 'E1', 'batch_id': 'missing'}
        self.assertEqual(self.press.request('/orders', body), (404, {'error': 'unknown_batch'}))
        body.update(batch_id='day', edition_id='missing')
        self.assertEqual(self.press.request('/orders', body), (404, {'error': 'unknown_edition'}))
        self.assertEqual(self.press.request('/orders/O1'), (404, {'error': 'unknown_order'}))
        self.assertEqual(self.issue(edition='E1')['delivery']['members'], [])

    def test_malformed_geometry(self):
        impression = self.prepare_run()
        invalid = deepcopy(impression)
        invalid['front'][0]['rect'][0] = True
        self.assertEqual(self.press.request('/sheets', self.sheet('P', invalid)),
                         (400, {'error': 'invalid_request'}))
        invalid = deepcopy(impression)
        invalid['fold']['end'] = [100, 101]
        self.assertEqual(self.press.request('/sheets', self.sheet('P', invalid)),
                         (400, {'error': 'invalid_request'}))
        self.assertEqual(self.issue(edition='E1')['delivery']['members'], [])
