import json
import unittest

from tests import ServiceTest, actions, sample


class WorkflowTests(ServiceTest):
    def test_request_samples(self):
        draft = sample('riddle.json')
        rehearsal = sample('performance.json')
        show_id = rehearsal['show_id']
        station = rehearsal['station']
        revision = self.publish(draft, rehearsal['draft_id'])
        self.open(revision, show_id, station)
        first, second = rehearsal['starts']
        queued = self.start(first, show_id, station)
        opening = self.start(second, show_id, station)
        observed = {
            'screen_before_a': queued['screen'],
            'a_screen': opening['screen'],
            'queued': opening['queued'],
            'events': actions(opening),
        }
        expected = {
            'screen_before_a': None,
            'a_screen': {'line_id': 'A', 'text': '钥匙在', 'ended': False},
            'queued': ['B'],
            'events': [('A', 'start', None), ('A', 'append', '钥匙在')],
        }
        self.assertEqual(observed, expected)

        choice = rehearsal['choice']
        self.post('/choose', show_id=show_id, **choice)
        original = self.get('/original', show_id=show_id, operation_id=choice['operation_id'])
        live = self.send(original, station)
        close = self.post('/close', show_id=show_id)
        seal_id = rehearsal['seal_id']
        receipt = self.post('/seal', show_id=show_id, seal_id=seal_id)
        self.restart()
        record = self.get('/read', seal_id=seal_id)
        self.assertEqual(receipt, record['receipt'])
        downstream = {
            'events': actions(record),
            'lines': record['lines'],
            'through': close['through'],
            'a_end_origin': record['events'][2]['origin']['operation_id'],
        }
        downstream_expected = {
            'events': [
                ('A', 'start', None), ('A', 'append', '钥匙在'), ('A', 'end', None),
                ('B', 'start', None), ('B', 'append', '请听铃声'), ('B', 'end', None),
            ],
            'lines': [{'line_id': 'A', 'text': '钥匙在'}, {'line_id': 'B', 'text': '请听铃声'}],
            'through': 6,
            'a_end_origin': 'director-1',
        }
        self.assertEqual(downstream, downstream_expected)
        self.assertEqual(actions(live), downstream['events'])
        scenario = {
            'case_id': 'V4.queued_next_line',
            'input': {'draft': draft, 'performance': rehearsal},
            'expected': expected,
            'actual': observed,
            'downstream_expected': downstream_expected,
            'downstream_actual': downstream,
            'code_paths': [
                'script/text.py', 'choice/dispatch.py', 'screen/intake.py',
                'screen/progression.py', 'show/closing.py', 'record/reconciliation.py',
            ],
            'oracle': '手算三份候选仅共享「钥匙在」。短稿定案不补字，A结束，B开播、出字并结束，共六笔实显事件。',
        }
        print('POINTWISE_SCENARIO ' + json.dumps(scenario, ensure_ascii=False), flush=True)

    def test_changed_original_cannot_change_queued_state(self):
        self.open(self.publish(sample('riddle.json')))
        queued = self.start('B')
        tampered = {**self.start_packet('B'), 'text': '提前散场'}
        error = self.send(tampered, expect=409)
        self.assertEqual(error['error']['code'], 'invalid_delivery')
        self.assertEqual(self.screen(), queued)
        opening = self.start('A')
        self.assertEqual(actions(opening), [('A', 'start', None), ('A', 'append', '钥匙在')])
        self.assertEqual(opening['queued'], ['B'])

    def test_cumulative_choice_can_be_first_delivery_for_its_line(self):
        self.open(self.publish(sample('riddle.json')))
        self.start('B')
        self.choose('long', 'first')
        final = self.choose('south', 'later')['delivery']
        finished = self.send(final)
        self.assertEqual(actions(finished), [
            ('A', 'start', None), ('A', 'append', '钥匙在南厅'), ('A', 'end', None),
            ('B', 'start', None), ('B', 'append', '请听铃声'), ('B', 'end', None),
        ])
        self.assertEqual(self.start('A'), finished)
        self.post('/close', show_id='show')
        self.post('/seal', show_id='show', seal_id='picked-before-start')
        record = self.get('/read', seal_id='picked-before-start')
        self.assertEqual([event['origin']['operation_id'] for event in record['events'][:3]], ['later'] * 3)


if __name__ == '__main__':
    unittest.main()
