from screen.progression import advance_lineup, apply_evidence
from screen.tail import accept_tail
from screen.view import project_view
from script.repository import transaction
from script.text import BusinessError
from show.lineup import require_line


def _check_assignment(station, performance, evidence):
    if performance is None or performance['status'] != 'open':
        raise BusinessError(409, 'wrong_assignment', 'target station has no open show')
    expected = (station, performance['show_id'], performance['release_id'])
    actual = (evidence['station'], evidence['show_id'], evidence['release_id'])
    if actual != expected or performance['station'] != station:
        raise BusinessError(409, 'wrong_assignment', 'delivery belongs to a different station assignment')
    require_line(performance['lineup'], evidence['line_id'])


def deliver(ledger, station, performance, evidence, remaining=None):
    _check_assignment(station, performance, evidence)
    show_id = performance['show_id']
    lineup = performance['lineup']
    with transaction(ledger.connection):
        presentation = ledger.load_presentation(show_id, lineup)
        if evidence['source'].get('kind') == 'tail':
            events = accept_tail(presentation, evidence)
            if events:
                ledger.commit_presentation(show_id, presentation, events)
        elif apply_evidence(presentation, evidence, remaining):
            events = advance_lineup(presentation, lineup)
            ledger.commit_presentation(show_id, presentation, events)
    snapshot = ledger.read_playback_snapshot(show_id, lineup)
    return project_view(performance, snapshot)
