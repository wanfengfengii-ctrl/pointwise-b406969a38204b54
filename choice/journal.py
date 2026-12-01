import json

from script.repository import encode


class ChoiceJournal:
    def __init__(self, connection):
        self.connection = connection

    def initialize(self):
        self.connection.executescript('''
            CREATE TABLE IF NOT EXISTS choice_heads (
                show_id TEXT NOT NULL REFERENCES performances(show_id),
                line_id TEXT NOT NULL,
                choice_order INTEGER NOT NULL CHECK (choice_order > 0),
                remaining TEXT NOT NULL,
                PRIMARY KEY (show_id, line_id)
            );
            CREATE TABLE IF NOT EXISTS choice_operations (
                show_id TEXT NOT NULL REFERENCES performances(show_id),
                operation_id TEXT NOT NULL,
                receipt TEXT NOT NULL,
                PRIMARY KEY (show_id, operation_id)
            );
        ''')

    def load_head(self, show_id, line_id):
        row = self.connection.execute('''
            SELECT choice_order, remaining FROM choice_heads
            WHERE show_id = ? AND line_id = ?
        ''', (show_id, line_id)).fetchone()
        if row is None:
            return None
        return {'order': row[0], 'remaining': json.loads(row[1])}

    def load_operation(self, show_id, operation_id):
        row = self.connection.execute('''
            SELECT receipt FROM choice_operations WHERE show_id = ? AND operation_id = ?
        ''', (show_id, operation_id)).fetchone()
        return json.loads(row[0]) if row is not None else None

    def commit_choice(self, receipt):
        self.connection.execute('''
            INSERT INTO choice_operations (show_id, operation_id, receipt) VALUES (?, ?, ?)
        ''', (receipt['show_id'], receipt['operation_id'], encode(receipt)))
        self.connection.execute('''
            INSERT INTO choice_heads (show_id, line_id, choice_order, remaining)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(show_id, line_id) DO UPDATE SET
                choice_order = excluded.choice_order, remaining = excluded.remaining
        ''', (receipt['show_id'], receipt['line_id'], receipt['order'], encode(receipt['remaining'])))
