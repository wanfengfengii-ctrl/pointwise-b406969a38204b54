import json

from script.releases import load_release
from script.repository import encode
from script.text import BusinessError
from show.lineup import build_lineup
from show.stations import bind_station


def initialize_performances(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS performances (
            show_id TEXT PRIMARY KEY,
            release_id TEXT NOT NULL,
            station TEXT NOT NULL,
            lineup TEXT NOT NULL,
            close_receipt TEXT
        )
    ''')


def _performance_row(connection, show_id):
    return connection.execute('''
        SELECT show_id, release_id, station, lineup, close_receipt
        FROM performances WHERE show_id = ?
    ''', (show_id,)).fetchone()


def open_performance(connection, repository, show_id, release_id, station):
    release = load_release(repository, release_id)
    if _performance_row(connection, show_id) is not None:
        raise BusinessError(409, 'show_exists', 'show identifier is already in use')
    lineup = build_lineup(release)
    connection.execute('''
        INSERT INTO performances (show_id, release_id, station, lineup)
        VALUES (?, ?, ?, ?)
    ''', (show_id, release_id, station, encode(lineup)))
    bind_station(connection, station, show_id)
    return load_performance(connection, show_id)


def load_performance(connection, show_id):
    row = _performance_row(connection, show_id)
    if row is None:
        raise BusinessError(404, 'show_not_found', 'show does not exist')
    receipt = json.loads(row[4]) if row[4] is not None else None
    return {
        'show_id': row[0],
        'release_id': row[1],
        'station': row[2],
        'lineup': json.loads(row[3]),
        'status': 'open' if receipt is None else 'closed',
        'close_receipt': receipt,
    }
