import json
from contextlib import contextmanager


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


@contextmanager
def transaction(connection, *, write=True):
    connection.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
    try:
        yield
        connection.commit()
    except BaseException:
        connection.rollback()
        raise


class ScriptRepository:
    def __init__(self, connection):
        self.connection = connection

    def initialize(self):
        self.connection.executescript('''
            CREATE TABLE IF NOT EXISTS drafts (
                draft_id TEXT PRIMARY KEY,
                document TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS releases (
                revision INTEGER PRIMARY KEY,
                draft_id TEXT NOT NULL REFERENCES drafts(draft_id),
                document TEXT NOT NULL
            );
        ''')

    def save_draft(self, draft_id, document):
        self.connection.execute('''
            INSERT INTO drafts (draft_id, document) VALUES (?, ?)
            ON CONFLICT(draft_id) DO UPDATE SET document = excluded.document
        ''', (draft_id, encode(document)))

    def load_draft(self, draft_id):
        row = self.connection.execute(
            'SELECT document FROM drafts WHERE draft_id = ?', (draft_id,)
        ).fetchone()
        return json.loads(row[0]) if row is not None else None

    def insert_release(self, draft_id, document):
        result = self.connection.execute(
            'INSERT INTO releases (draft_id, document) VALUES (?, ?)',
            (draft_id, encode(document)),
        )
        return f'R{result.lastrowid}'

    def load_release(self, release_id):
        digits = release_id[1:]
        if (not release_id.startswith('R') or not digits.isascii()
                or not digits.isdecimal() or digits.startswith('0') or len(digits) > 19):
            return None
        row = self.connection.execute(
            'SELECT draft_id, document FROM releases WHERE revision = ?', (digits,)
        ).fetchone()
        if row is None:
            return None
        document = json.loads(row[1])
        return {'release_id': release_id, 'draft_id': row[0], 'lines': document['lines']}
