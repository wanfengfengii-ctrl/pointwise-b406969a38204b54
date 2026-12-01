from script.repository import encode
from script.text import BusinessError
from show.opening import load_performance
from show.stations import release_station


def close_performance(connection, ledger, show_id):
    performance = load_performance(connection, show_id)
    if performance['close_receipt'] is not None:
        return performance['close_receipt']
    lineup = performance['lineup']
    snapshot = ledger.read_playback_snapshot(show_id, lineup)
    presentation = snapshot['presentation']
    ended = {line_id for line_id, progress in presentation['lines'].items() if progress['ended']}
    actual_ends = [event['line_id'] for event in snapshot['events'] if event['kind'] == 'end']
    if ended != set(lineup) or actual_ends != lineup:
        raise BusinessError(409, 'not_finished', 'every official line must have actually ended')
    receipt = {
        'show_id': show_id,
        'release_id': performance['release_id'],
        'station': performance['station'],
        'through': presentation['last_seq'],
    }
    connection.execute(
        'UPDATE performances SET close_receipt = ? WHERE show_id = ?',
        (encode(receipt), show_id),
    )
    release_station(connection, performance['station'], show_id)
    return receipt


def get_close_receipt(connection, show_id):
    receipt = load_performance(connection, show_id)['close_receipt']
    if receipt is None:
        raise BusinessError(409, 'not_closed', 'show has no formal close receipt')
    return receipt
