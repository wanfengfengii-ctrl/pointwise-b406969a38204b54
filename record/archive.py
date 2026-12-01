import json

from script.repository import encode


class RecordArchive:
    def __init__(self, connection):
        self.connection = connection

    def initialize(self):
        self.connection.execute('''
            CREATE TABLE IF NOT EXISTS sealed_records (
                seal_id TEXT PRIMARY KEY,
                show_id TEXT NOT NULL,
                receipt TEXT NOT NULL,
                record TEXT NOT NULL
            )
        ''')

    def find_seal(self, seal_id):
        row = self.connection.execute('''
            SELECT show_id, receipt, record FROM sealed_records WHERE seal_id = ?
        ''', (seal_id,)).fetchone()
        if row is None:
            return None
        return {'show_id': row[0], 'receipt': json.loads(row[1]), 'record': json.loads(row[2])}

    def insert_seal(self, seal_id, show_id, receipt, record):
        self.connection.execute('''
            INSERT INTO sealed_records (seal_id, show_id, receipt, record) VALUES (?, ?, ?, ?)
        ''', (seal_id, show_id, encode(receipt), encode(record)))
