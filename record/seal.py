from record.reconciliation import reconcile_playback
from script.repository import transaction
from script.text import BusinessError
from show.closing import get_close_receipt
from show.opening import load_performance


def seal(connection, repository, journal, ledger, archive, show_id, seal_id):
    with transaction(archive.connection):
        original = archive.find_seal(seal_id)
        if original is not None:
            if original['show_id'] != show_id:
                raise BusinessError(409, 'seal_conflict', 'seal identifier belongs to another show')
            return original['receipt']

        close_receipt = get_close_receipt(connection, show_id)
        performance = load_performance(connection, show_id)
        record = reconcile_playback(repository, journal, ledger, performance, close_receipt)
        receipt = {
            'show_id': show_id,
            'seal_id': seal_id,
            'release_id': performance['release_id'],
            'through': close_receipt['through'],
        }
        record['receipt'] = receipt
        archive.insert_seal(seal_id, show_id, receipt, record)
    return receipt
