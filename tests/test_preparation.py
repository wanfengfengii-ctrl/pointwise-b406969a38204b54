from tests import ServiceTest, line, sample


class PreparationTests(ServiceTest):
    def test_release_survives_draft_edit(self):
        old_id = self.publish({'lines': [line('A', '请听铃声'), line('B', '请坐')]})
        revised = {'lines': [line('B', '请坐'), line('A', '现在散场')]}
        self.post('/draft', draft_id='program', draft=revised)
        new_id = self.post('/release', draft_id='program')['release_id']
        self.restart()
        self.assertEqual(self.open(old_id)['lineup'], ['A', 'B'])
        self.assertEqual(self.open(new_id, 'second', 'side')['lineup'], ['B', 'A'])
        self.assertEqual(self.start('A')['screen']['text'], '请听铃声')
        self.start('B', 'second', 'side')
        self.assertEqual(self.start('A', 'second', 'side')['screen']['text'], '现在散场')

    def test_nfc_roundtrip_preserves_whitespace(self):
        raw_caption = ' e\u0301 💡 '
        revision = self.publish({'lines': [line('A', raw_caption)]})
        stored_draft = self.get('/draft', draft_id='program')['draft']
        self.assertEqual(stored_draft['lines'][0]['candidates'][0]['body'], raw_caption)
        self.open(revision)
        self.assertEqual(self.start('A')['screen']['text'], ' é 💡 ')

    def test_invalid_cue_rejected(self):
        draft = sample('riddle.json')
        draft['lines'][0]['cues']['unknown'] = ['missing']
        self.post('/draft', draft_id='program', draft=draft)
        error = self.post('/release', 422, draft_id='program')
        self.assertEqual(error['error']['field'], 'lines[0].cues[unknown][0]')
        self.assertNotIn('release_id', error)
        draft['lines'][0]['cues']['unknown'] = ['north']
        self.assertEqual(self.publish(draft), 'R1')

    def test_cross_line_candidate_cannot_be_used_as_a_cue(self):
        draft = {'lines': [line('A', '第一句', 'first'), line('B', '第二句', 'second')]}
        draft['lines'][0]['cues'] = {'signal': ['second']}
        self.post('/draft', draft_id='program', draft=draft)
        error = self.post('/release', 422, draft_id='program')
        self.assertEqual(error['error']['field'], 'lines[0].cues[signal][0]')
        self.assertNotIn('release_id', error)
        draft['lines'][0]['cues']['signal'] = ['first']
        self.assertEqual(self.publish(draft), 'R1')

    def test_invalid_body_reports_its_field_without_publishing(self):
        for candidate in ({'id': 'only'}, {'id': 'only', 'body': 12}):
            with self.subTest(candidate=candidate):
                draft = {'lines': [{'id': 'A', 'candidates': [candidate]}]}
                self.post('/draft', draft_id='program', draft=draft)
                error = self.post('/release', 422, draft_id='program')
                self.assertEqual(error['error']['field'], 'lines[0].candidates[0].body')
                self.assertNotIn('release_id', error)
        self.assertEqual(self.publish({'lines': [line('A', '')]}), 'R1')

    def test_occupied_station_does_not_leave_a_second_show(self):
        revision = self.publish({'lines': [line('A', '开场')]})
        self.open(revision)
        error = self.post('/open', 409, show_id='second', station='main', release_id=revision)
        self.assertEqual(error['error']['code'], 'station_busy')
        self.assertEqual(self.get('/view', 404, show_id='second')['error']['code'], 'show_not_found')
        self.assertEqual(self.start('A')['screen']['text'], '开场')
        self.assertEqual(self.open(revision, 'second', 'side')['station'], 'side')

    def test_reinitialize_preserves_draft_edits(self):
        old_id = self.publish({'lines': [line('A', '原稿')]})
        edited = {'lines': [line('A', '排练新稿')]}
        self.post('/draft', draft_id='program', draft=edited)
        self.restart()
        self.restart()
        self.assertEqual(self.get('/draft', draft_id='program')['draft'], edited)
        self.get('/draft', 404, draft_id='riddle')
        self.open(old_id)
        self.assertEqual(self.start('A')['screen']['text'], '原稿')
        self.assertEqual(self.post('/release', draft_id='program')['release_id'], 'R2')
