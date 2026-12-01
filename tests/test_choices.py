from tests import ServiceTest, sample


class ChoiceTests(ServiceTest):
    def setUp(self):
        super().setUp()
        self.open(self.publish(sample('riddle.json')))

    def test_conflicting_cues_preserve_choice(self):
        first = self.choose('long', 'first')
        self.assertEqual(first['remaining'], ['north', 'south'])
        error = self.choose('short', 'conflict', expect=409)
        self.assertEqual(error['error']['code'], 'no_candidates')
        self.assertEqual(self.get('/choice', show_id='show', operation_id='first'), first)
        self.assertEqual(self.get('/original', show_id='show', operation_id='first'), first['delivery'])
        missing = self.get('/choice', 404, show_id='show', operation_id='conflict')
        self.assertEqual(missing['error']['code'], 'choice_not_found')
        self.get('/original', 404, show_id='show', operation_id='conflict')
        next_choice = self.choose('south', 'next')
        self.assertEqual((next_choice['order'], next_choice['remaining']), (2, ['south']))
        self.assertEqual(self.choose('long', 'first'), first)

    def test_same_operation_different_inputs_are_rejected(self):
        first = self.choose('long', 'original')
        self.assertEqual(self.choose('north', 'original', expect=409)['error']['code'], 'operation_conflict')
        changed_line = self.choose('long', 'original', line_id='B', expect=409)
        self.assertEqual(changed_line['error']['code'], 'operation_conflict')
        self.assertEqual(self.get('/original', show_id='show', operation_id='original'), first['delivery'])
        self.assertEqual(self.choose('south', 'next')['order'], 2)

    def test_original_replay_survives_narrower_choice_and_restart(self):
        first = self.choose('long', 'original')
        later = self.choose('south', 'later')
        self.assertEqual(later['remaining'], ['south'])
        self.restart()
        self.assertEqual(self.choose('long', 'original'), first)
        self.assertEqual(self.get('/original', show_id='show', operation_id='original'), first['delivery'])
        self.assertEqual(self.choose('south', 'later'), later)
        same_set = self.choose('south', 'another')
        self.assertEqual((same_set['order'], same_set['remaining']), (3, ['south']))
