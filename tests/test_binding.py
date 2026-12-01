from tests.workroom import StationTests


class BindingTests(StationTests):
    def test_reuse_previous_edition(self):
        order = self.day_order()
        receipt = self.receive(order)
        self.press.stop()
        self.assertEqual(self.place(receipt, 'C', 'S1', ['Y'], ['normal']),
                         (409, {'error': 'shortage'}), 'INCIDENT_SHEET_FIT: Y requires rotated')
        self.assertEqual(self.bindery.request('/copies/C'), (404, {'error': 'unknown_copy'}))
        outer = {'copy_id': 'C', 'slot_id': 'S1', 'paper_id': 'Y', 'direction': 'rotated'}
        self.assertEqual(self.place(receipt, 'C', 'S1', ['Y'], ['rotated']), (200, outer),
                         'INCIDENT_SHEET_FIT: previous edition Y fits when rotated')
        inner = {'copy_id': 'C', 'slot_id': 'S2', 'paper_id': 'Q', 'direction': 'normal'}
        self.assertEqual(self.place(receipt, 'C', 'S2', ['Q'], ['normal']), (200, inner))
        self.assertEqual(self.ok(self.bindery, '/copies/C/finish', {}),
                         {'copy_id': 'C', 'placements': [outer, inner]})

    def test_joint_fit(self):
        receipt = self.receive(self.day_order())
        self.press.stop()
        self.assertEqual(self.place(receipt, 'C', 'S2', ['Q'], ['normal'])[0], 200)
        prior = self.ok(self.bindery, '/copies/C')
        for paper, directions in [('X', ['normal', 'rotated']), ('X', ['normal']),
                                  ('F', ['normal', 'rotated']), ('Y', ['normal'])]:
            with self.subTest(paper=paper, directions=directions):
                self.assertEqual(self.place(receipt, 'C', 'S1', [paper], directions),
                                 (409, {'error': 'shortage'}), f'INCIDENT_SHEET_FIT: {paper} {directions}')
                self.assertEqual(self.ok(self.bindery, '/copies/C'), prior)
        self.assertEqual(self.place(receipt, 'C', 'S1', ['Z'], ['normal']),
                         (200, {'copy_id': 'C', 'slot_id': 'S1', 'paper_id': 'Z', 'direction': 'normal'}))

    def test_rotated_fold(self):
        self.freeze('E1', self.register_pages(4), 'offset')
        self.register_run()
        for paper, x in [('Aligned', 110), ('Off', 90)]:
            fold = {'start': [x, 0], 'end': [x, 100]}
            observed = self.impression(['r1', 'r4'], ['r3', 'r2'], fold)
            self.ok(self.press, '/sheets', self.sheet(paper, observed))
        receipt = self.receive(self.issue(edition='E1'))
        self.press.stop()
        self.assertEqual(self.place(receipt, 'C', 'S1', ['Off'], ['rotated']), (409, {'error': 'shortage'}))
        self.assertEqual(self.place(receipt, 'C', 'S1', ['Aligned'], ['rotated']),
                         (200, {'copy_id': 'C', 'slot_id': 'S1', 'paper_id': 'Aligned', 'direction': 'rotated'}))

    def test_candidate_order_and_size(self):
        order = self.day_order()
        receipt = self.receive(order)
        self.assertEqual(self.place(receipt, 'A', 'S1', ['unknown', 'Y', 'Z'], ['normal', 'rotated']),
                         (200, {'copy_id': 'A', 'slot_id': 'S1', 'paper_id': 'Y', 'direction': 'rotated'}))
        self.assertEqual(self.place(receipt, 'B', 'S1', ['Y', 'Z'], ['rotated', 'normal']),
                         (200, {'copy_id': 'B', 'slot_id': 'S1', 'paper_id': 'Z', 'direction': 'normal'}))
        self.register_run('wide', width=210)
        observed = self.impression(['r8', 'r1'], ['r2', 'r7'])
        observed['width'] = 210
        self.ok(self.press, '/sheets', self.sheet('Wide', observed, batch='wide'))
        wide = self.receive(self.issue(order='WideOrder', batch='wide'))
        self.assertEqual(self.place(wide, 'C', 'S1', ['Wide'], ['normal']), (409, {'error': 'shortage'}))

    def test_paper_exclusion(self):
        self.register_pages(1)
        self.freeze('E1', ['r1'] * 8)
        self.register_run()
        self.ok(self.press, '/sheets', self.sheet('P', self.impression(['r1', 'r1'], ['r1', 'r1'])))
        first = self.receive(self.issue(order='O1', edition='E1'))
        other = self.receive(self.issue(order='O2', edition='E1'))
        self.press.stop()
        actual = {'copy_id': 'A', 'slot_id': 'S1', 'paper_id': 'P', 'direction': 'normal'}
        self.assertEqual(self.place(first, 'A', 'S1', ['P'], ['rotated', 'normal']), (200, actual))
        self.assertEqual(self.place(first, 'A', 'S2', ['P'], ['normal']), (409, {'error': 'paper_used'}))
        self.assertEqual(self.place(other, 'A', 'S2', ['P'], ['normal']),
                         (409, {'error': 'copy_receipt_conflict'}))
        self.assertEqual(self.place(other, 'B', 'S1', ['P'], ['normal']), (409, {'error': 'paper_used'}))
        self.restart_bindery()
        self.assertEqual(self.place(other, 'B', 'S1', ['P'], ['normal']), (409, {'error': 'paper_used'}))
        self.assertEqual(self.ok(self.bindery, '/copies/A')['placements'], [actual])
        self.assertEqual(self.bindery.request('/copies/B'), (404, {'error': 'unknown_copy'}))

    def test_completed_copy(self):
        receipt = self.receive(self.day_order())
        self.press.stop()
        q = self.place(receipt, 'A', 'S2', ['Q'], ['normal'])
        z = self.place(receipt, 'A', 'S1', ['Z'], ['normal'])
        self.assertEqual((q[0], z[0]), (200, 200))
        complete = {'copy_id': 'A', 'placements': [
            {'copy_id': 'A', 'slot_id': 'S1', 'paper_id': 'Z', 'direction': 'normal'},
            {'copy_id': 'A', 'slot_id': 'S2', 'paper_id': 'Q', 'direction': 'normal'},
        ]}
        self.assertEqual(self.ok(self.bindery, '/copies/A/finish', {}), complete)
        self.assertEqual(self.place(receipt, 'B', 'S1', ['Z'], ['normal']), (409, {'error': 'paper_used'}))
        self.assertEqual(self.place(receipt, 'B', 'S1', ['Y'], ['rotated'])[0], 200)
        self.assertEqual(self.place(receipt, 'A', 'S1', ['Y'], ['rotated']), (409, {'error': 'copy_complete'}))
        self.assertEqual(self.bindery.request('/copies/B/finish', {}), (409, {'error': 'incomplete_copy'}))
        self.assertEqual(self.bindery.request('/completions/B'), (404, {'error': 'no_completion'}))
        self.restart_bindery()
        self.assertEqual(self.ok(self.bindery, '/completions/A'), complete)
        self.assertEqual(self.ok(self.bindery, '/copies/A/finish', {}), complete)
        self.assertEqual(self.ok(self.bindery, '/copies/B')['placements'][0]['paper_id'], 'Y')
        self.assertFalse(self.ok(self.bindery, '/copies/B')['complete'])
