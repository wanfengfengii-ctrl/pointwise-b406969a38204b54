import json

from script.repository import encode, transaction
from show.lineup import next_line


class ScreenLedger:
    def __init__(self, connection):
        self.connection = connection

    def initialize(self):
        self.connection.executescript('''
            CREATE TABLE IF NOT EXISTS presentations (
                show_id TEXT PRIMARY KEY,
                state TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS screen_events (
                show_id TEXT NOT NULL REFERENCES presentations(show_id),
                seq INTEGER NOT NULL CHECK (seq > 0),
                event TEXT NOT NULL,
                PRIMARY KEY (show_id, seq)
            );
        ''')

    def load_presentation(self, show_id, lineup):
        row = self.connection.execute(
            'SELECT state FROM presentations WHERE show_id = ?', (show_id,)
        ).fetchone()
        if row is not None:
            return json.loads(row[0])
        return {
            'active_line': next_line(lineup),
            'screen_line': None,
            'lines': {},
            'last_seq': 0,
        }

    def commit_presentation(self, show_id, presentation, events):
        previous_seq = presentation['last_seq']
        presentation['last_seq'] += len(events)
        self.connection.execute('''
            INSERT INTO presentations (show_id, state) VALUES (?, ?)
            ON CONFLICT(show_id) DO UPDATE SET state = excluded.state
        ''', (show_id, encode(presentation)))
        self.connection.executemany(
            'INSERT INTO screen_events (show_id, seq, event) VALUES (?, ?, ?)',
            [(show_id, seq, encode(event)) for seq, event in enumerate(events, previous_seq + 1)],
        )

    def read_playback_snapshot(self, show_id, lineup):
        with transaction(self.connection, write=False):
            presentation = self.load_presentation(show_id, lineup)
            rows = self.connection.execute('''
                SELECT seq, event FROM screen_events WHERE show_id = ? ORDER BY seq
            ''', (show_id,)).fetchall()
        events = [{**json.loads(event), 'seq': seq} for seq, event in rows]
        return {'presentation': presentation, 'events': events}
