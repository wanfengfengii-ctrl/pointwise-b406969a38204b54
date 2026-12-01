import sqlite3
from contextlib import closing

from tests import ServiceTest, actions, line, sample


class RecordTests(ServiceTest):
    def _finish_single_line(self):
        self.open(self.publish({'lines': [line('A', '演出结束')]}))
        self.start('A')
        return self.post('/close', show_id='show')

    def test_unfinished_show_cannot_seal(self):
        revision = self.publish(sample('riddle.json'))
        self.open(revision)
        self.start('B')
        before = self.start('A')
        error = self.post('/close', 409, show_id='show')
        self.assertEqual(error['error']['code'], 'not_finished')
        self.assertEqual(self.screen(), before)
        busy = self.post('/open', 409, show_id='new', release_id=revision, station='main')
        self.assertEqual(busy['error']['code'], 'station_busy')
        seal = self.post('/seal', 409, show_id='show', seal_id='matinee-record')
        self.assertEqual(seal['error']['code'], 'not_closed')
        self.assertEqual(self.get('/read', 404, seal_id='matinee-record')['error']['code'], 'record_not_found')
        self.send(self.choose('short', 'resolve')['delivery'])
        self.assertEqual(self.post('/close', show_id='show')['through'], 6)

    def test_sealed_show_reopens_and_reads(self):
        close_receipt = self._finish_single_line()
        receipt = self.post('/seal', show_id='show', seal_id='matinee-record')
        original = self.get('/read', seal_id='matinee-record')
        self.assertEqual(original['close'], {**close_receipt, 'kind': 'close'})
        self.assertEqual(original['lines'], [{'line_id': 'A', 'text': '演出结束'}])
        self.assertEqual(actions(original), [('A', 'start', None), ('A', 'append', '演出结束'), ('A', 'end', None)])
        self.assertEqual([event['origin']['kind'] for event in original['events']], ['start', 'start', 'start'])
        self.assertEqual(original['receipt'], receipt)
        self.restart()
        self.assertEqual(self.post('/close', show_id='show'), close_receipt)
        self.assertEqual(self.get('/read', seal_id='matinee-record'), original)
        self.assertEqual(self.post('/seal', show_id='show', seal_id='matinee-record'), receipt)

    def test_reinitialize_preserves_seal_and_rejects_foreign_reuse(self):
        close_receipt = self._finish_single_line()
        receipt = self.post('/seal', show_id='show', seal_id='saved')
        original = self.get('/read', seal_id='saved')
        self.restart()
        self.restart()
        self.open(close_receipt['release_id'], 'second')
        self.start('A', 'second')
        self.post('/close', show_id='second')
        conflict = self.post('/seal', 409, show_id='second', seal_id='saved')
        self.assertEqual(conflict['error']['code'], 'seal_conflict')
        self.assertEqual(self.get('/read', seal_id='saved'), original)
        self.assertEqual(self.post('/seal', show_id='show', seal_id='saved'), receipt)

    def test_actual_event_provenance(self):
        draft = sample('riddle.json')
        first = draft['lines'][0]
        first['candidates'][0]['body'] = '钥匙在北厅柜里'
        first['candidates'].append({'id': 'arch', 'body': '钥匙在北厅门边'})
        first['cues']['northward'] = ['north', 'arch']
        self.open(self.publish(draft))
        self.start('B')
        self.start('A')
        self.send(self.choose('northward', 'northward')['delivery'])
        self.send(self.choose('north', 'cabinet')['delivery'])
        self.post('/close', show_id='show')
        self.post('/seal', show_id='show', seal_id='sources')
        self.restart()
        record = self.get('/read', seal_id='sources')
        self.assertEqual(record['lines'], [
            {'line_id': 'A', 'text': '钥匙在北厅柜里'}, {'line_id': 'B', 'text': '请听铃声'},
        ])
        self.assertEqual(actions(record)[:5], [
            ('A', 'start', None), ('A', 'append', '钥匙在'), ('A', 'append', '北厅'),
            ('A', 'append', '柜里'), ('A', 'end', None),
        ])
        evidence = [(event['origin']['kind'], event['origin'].get('operation_id'), event['origin']['order'])
                    for event in record['events'][:5]]
        self.assertEqual(evidence, [
            ('start', None, 0), ('start', None, 0), ('choice', 'northward', 1),
            ('choice', 'cabinet', 2), ('choice', 'cabinet', 2),
        ])
        self.assertEqual([event['seq'] for event in record['events']], list(range(1, 9)))

    def test_incomplete_evidence_cannot_be_sealed(self):
        self._finish_single_line()
        with closing(sqlite3.connect(self.directory / 'screen.sqlite3')) as connection:
            with connection:
                removed = connection.execute(
                    'DELETE FROM screen_events WHERE show_id = ? AND seq = ?', ('show', 2)
                )
                self.assertEqual(removed.rowcount, 1)
        error = self.post('/seal', 409, show_id='show', seal_id='missing')
        self.assertEqual(error['error']['code'], 'evidence_incomplete')
        self.assertEqual(self.get('/read', 404, seal_id='missing')['error']['code'], 'record_not_found')
