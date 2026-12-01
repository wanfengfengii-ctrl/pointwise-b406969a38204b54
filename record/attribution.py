from choice.dispatch import make_start_delivery
from choice.lookup import get_choice_receipt
from script.releases import load_release
from script.text import BusinessError
from show.lineup import require_line


def missing_evidence(reason):
    return BusinessError(409, 'evidence_incomplete', reason)


def resolve_event_details(repository, journal, performance, event):
    source = event.get('source')
    if not isinstance(source, dict):
        raise missing_evidence('event has no source reference')
    line_id = event.get('line_id')
    try:
        position = require_line(performance['lineup'], line_id)
        if source == {'kind': 'start'}:
            release = load_release(repository, performance['release_id'])
            line = release['lines'][position]
            packet = make_start_delivery(performance, line)
            remaining = [candidate['id'] for candidate in line['candidates']]
        elif source.get('kind') == 'choice' and isinstance(source.get('operation_id'), str):
            receipt = get_choice_receipt(journal, performance['show_id'], source['operation_id'])
            packet = receipt['delivery']
            remaining = receipt['remaining']
        else:
            raise missing_evidence('event source is not a start or an original choice')
    except BusinessError as error:
        if error.status == 404:
            raise missing_evidence('event references unavailable source material') from error
        raise

    identity = (packet['show_id'], packet['release_id'], packet['station'], packet['line_id'])
    expected = (performance['show_id'], performance['release_id'], performance['station'], line_id)
    if identity != expected or packet['source'] != source or packet['order'] != event.get('order'):
        raise missing_evidence('event source does not match its frozen line or evidence order')

    origin = {
        **packet['source'],
        'show_id': packet['show_id'],
        'release_id': packet['release_id'],
        'line_id': packet['line_id'],
        'order': packet['order'],
    }
    return origin, packet, remaining


def resolve_event_origin(repository, journal, performance, event):
    origin, packet, _ = resolve_event_details(repository, journal, performance, event)
    return origin, packet


def resolve_close_origin(performance, receipt):
    if performance['close_receipt'] != receipt or performance['status'] != 'closed':
        raise missing_evidence('close receipt is not the formal receipt for this show')
    for field in ('show_id', 'release_id', 'station'):
        if receipt.get(field) != performance[field]:
            raise missing_evidence('close receipt does not match the frozen assignment')
    through = receipt.get('through')
    if type(through) is not int or through < 1:
        raise missing_evidence('close receipt has no valid event boundary')
    return {**receipt, 'kind': 'close'}
