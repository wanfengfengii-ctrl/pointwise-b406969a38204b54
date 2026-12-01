from tests import ServiceTest, actions, line, sample


class PlaybackTests(ServiceTest):
    def test_single_script_playback(self):
        revision = self.publish({'lines': [line('A', '欢迎'), line('B', '请坐')]})
        self.open(revision)
        first = self.start('A')
        self.assertEqual(first['active_line'], 'B')
        self.assertEqual(first['screen'], {'line_id': 'A', 'text': '欢迎', 'ended': True})
        snapshot = self.start('B')
        self.assertEqual(actions(snapshot), [
            ('A', 'start', None), ('A', 'append', '欢迎'), ('A', 'end', None),
            ('B', 'start', None), ('B', 'append', '请坐'), ('B', 'end', None),
        ])
        self.assertIsNone(snapshot['active_line'])
        self.assertEqual([event['seq'] for event in snapshot['events']], list(range(1, 7)))

    def test_empty_body_opens_and_ends_without_an_append(self):
        self.open(self.publish({'lines': [line('A', ''), line('B', '下一句')]}))
        self.start('B')
        snapshot = self.start('A')
        self.assertEqual(actions(snapshot), [
            ('A', 'start', None), ('A', 'end', None),
            ('B', 'start', None), ('B', 'append', '下一句'), ('B', 'end', None),
        ])
        self.assertEqual(snapshot['lines'][0]['text'], '')

    def test_unknown_show_returns_not_found(self):
        error = self.get('/view', 404, show_id='unknown')
        self.assertEqual(error['error']['code'], 'show_not_found')

    def test_short_choice_releases_next(self):
        self.open(self.publish(sample('riddle.json')))
        queued = self.start('B')
        self.assertEqual(queued['queued'], ['B'])
        self.assertIsNone(queued['screen'])
        self.assertEqual(queued['events'], [])
        open_line = self.start('A')
        self.assertEqual(open_line['screen'], {'line_id': 'A', 'text': '钥匙在', 'ended': False})
        self.assertEqual(open_line['active_line'], 'A')
        self.assertEqual(open_line['queued'], ['B'])
        self.assertEqual(actions(open_line), [('A', 'start', None), ('A', 'append', '钥匙在')])

        receipt = self.choose('short', 'short-choice')
        packet = self.get('/original', show_id='show', operation_id='short-choice')
        self.assertEqual(packet, receipt['delivery'])
        finished = self.send(packet)
        self.assertEqual(actions(finished), [
            ('A', 'start', None), ('A', 'append', '钥匙在'), ('A', 'end', None),
            ('B', 'start', None), ('B', 'append', '请听铃声'), ('B', 'end', None),
        ])
        self.assertEqual(finished['lines'][0]['status'], 'ended')
        self.assertEqual(finished['events'][2]['source'], {'kind': 'choice', 'operation_id': 'short-choice'})
        self.assertEqual(finished['queued'], [])
        self.assertEqual(self.send(packet), finished)

    def test_identical_normalized_bodies_end_immediately(self):
        opening = line('A', 'e\u0301 ', 'first')
        opening['candidates'].append({'id': 'second', 'body': 'é '})
        self.open(self.publish({'lines': [opening, line('B', '完')]}))
        self.start('B')
        result = self.start('A')
        self.assertEqual(actions(result), [
            ('A', 'start', None), ('A', 'append', 'é '), ('A', 'end', None),
            ('B', 'start', None), ('B', 'append', '完'), ('B', 'end', None),
        ])
        self.assertEqual(result['events'][2]['source'], {'kind': 'start'})

    def test_previous_show_delivery_ignored(self):
        revision = self.publish(sample('riddle.json'))
        self.open(revision, 'earlier')
        self.start('B', 'earlier')
        self.start('A', 'earlier')
        old_packet = self.choose('north', 'north-choice', 'earlier')['delivery']
        self.send(old_packet)
        self.post('/close', show_id='earlier')

        self.open(revision)
        self.start('B')
        before = self.start('A')
        error = self.send(old_packet, expect=409)
        self.assertEqual(error['error']['code'], 'wrong_assignment')
        self.assertEqual(self.screen(), before)
        self.assertEqual(before['queued'], ['B'])
        self.assertEqual(actions(before), [('A', 'start', None), ('A', 'append', '钥匙在')])

    def test_late_intermediate_choice(self):
        self.open(self.publish(sample('riddle.json')))
        self.start('B')
        initial = self.start('A')
        self.assertEqual(initial['screen']['text'], '钥匙在')
        middle = self.choose('long', 'long-choice')['delivery']
        final = self.choose('south', 'south-choice')['delivery']
        finished = self.send(final)
        self.assertEqual(actions(finished), [
            ('A', 'start', None), ('A', 'append', '钥匙在'), ('A', 'append', '南厅'),
            ('A', 'end', None), ('B', 'start', None), ('B', 'append', '请听铃声'), ('B', 'end', None),
        ])
        self.assertEqual(finished['lines'][0]['text'], '钥匙在南厅')
        self.assertEqual(finished['lines'][0]['order'], 2)
        self.assertIsNone(finished['active_line'])
        self.restart()
        self.assertEqual(self.screen(), finished)
        self.assertEqual(self.send(final), finished)
        self.assertEqual(self.send(middle), finished)
        self.assertEqual(self.start('A'), finished)
