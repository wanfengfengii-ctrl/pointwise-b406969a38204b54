from script.text import BusinessError


def initialize_stations(connection):
    connection.execute('''
        CREATE TABLE IF NOT EXISTS station_assignments (
            station TEXT PRIMARY KEY,
            show_id TEXT NOT NULL UNIQUE REFERENCES performances(show_id)
        )
    ''')


def active_assignment(connection, station):
    row = connection.execute(
        'SELECT show_id FROM station_assignments WHERE station = ?', (station,)
    ).fetchone()
    return row[0] if row is not None else None


def bind_station(connection, station, show_id):
    if active_assignment(connection, station) is not None:
        raise BusinessError(409, 'station_busy', 'station is already assigned to an open show')
    connection.execute(
        'INSERT INTO station_assignments (station, show_id) VALUES (?, ?)',
        (station, show_id),
    )


def release_station(connection, station, show_id):
    deleted = connection.execute(
        'DELETE FROM station_assignments WHERE station = ? AND show_id = ?',
        (station, show_id),
    )
    if deleted.rowcount != 1:
        raise BusinessError(409, 'wrong_assignment', 'show no longer owns this station')
