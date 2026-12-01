import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
from unittest import TestCase
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from show.http import serve


SAMPLES = Path(__file__).resolve().parents[1] / 'samples'


def sample(name):
    return json.loads((SAMPLES / name).read_text(encoding='utf-8'))


def line(line_id, body, candidate='only'):
    return {'id': line_id, 'candidates': [{'id': candidate, 'body': body}]}


def actions(snapshot):
    return [(event['line_id'], event['kind'], event.get('text')) for event in snapshot['events']]


class ServiceTest(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.server = None
        self.addCleanup(self.stop)
        self.restart()

    def stop(self):
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            self.worker.join()
            self.server = None

    def restart(self):
        self.stop()
        self.server = serve(self.directory, port=0)
        self.worker = Thread(target=self.server.serve_forever, kwargs={'poll_interval': 0.02})
        self.worker.start()
        self.base = f'http://127.0.0.1:{self.server.server_port}'

    def _call(self, request, expect):
        try:
            response = urlopen(request, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            body = json.load(response)
            self.assertEqual(response.status, expect, body)
        return body

    def get(self, path, expect=200, **fields):
        url = self.base + path + '?' + urlencode(fields)
        return self._call(Request(url), expect)

    def post(self, path, expect=200, **fields):
        request = Request(self.base + path, json.dumps(fields).encode('utf-8'),
                          {'Content-Type': 'application/json'}, method='POST')
        return self._call(request, expect)

    def publish(self, document, draft_id='program'):
        self.post('/draft', draft_id=draft_id, draft=document)
        return self.post('/release', draft_id=draft_id)['release_id']

    def open(self, release_id, show_id='show', station='main'):
        return self.post('/open', show_id=show_id, release_id=release_id, station=station)

    def start_packet(self, line_id, show_id='show'):
        return self.get('/start', show_id=show_id, line_id=line_id)

    def send(self, packet, station='main', expect=200):
        return self.post('/deliver', expect, station=station, delivery=packet)

    def start(self, line_id, show_id='show', station='main'):
        return self.send(self.start_packet(line_id, show_id), station)

    def choose(self, cue, operation_id, show_id='show', line_id='A', expect=200):
        return self.post('/choose', expect, show_id=show_id, line_id=line_id,
                         cue=cue, operation_id=operation_id)

    def screen(self, show_id='show'):
        return self.get('/view', show_id=show_id)
