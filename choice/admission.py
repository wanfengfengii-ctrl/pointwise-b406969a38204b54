from choice.dispatch import make_choice_delivery
from choice.reduction import initial_candidates, reduce_candidates
from script.cues import lookup_cue_candidates
from script.releases import load_release
from script.text import BusinessError
from show.lineup import require_line
from show.opening import load_performance


def choose(connection, repository, journal, show_id, line_id, cue, operation_id):
    performance = load_performance(connection, show_id)
    old_receipt = journal.load_operation(show_id, operation_id)
    if old_receipt is not None:
        if (old_receipt['line_id'], old_receipt['cue']) != (line_id, cue):
            raise BusinessError(409, 'operation_conflict', 'operation identifier belongs to other inputs')
        return old_receipt
    if performance['status'] != 'open':
        raise BusinessError(409, 'show_closed', 'a closed show accepts no new choices')

    position = require_line(performance['lineup'], line_id)
    line = load_release(repository, performance['release_id'])['lines'][position]
    allowed = lookup_cue_candidates(line, cue)
    head = journal.load_head(show_id, line_id)
    if head is None:
        current = initial_candidates(line)
        order = 1
    else:
        current = head['remaining']
        order = head['order'] + 1
    remaining = reduce_candidates(current, allowed)
    receipt = {
        'show_id': show_id,
        'line_id': line_id,
        'cue': cue,
        'operation_id': operation_id,
        'order': order,
        'remaining': remaining,
        'delivery': make_choice_delivery(performance, line, remaining, order, operation_id),
    }
    journal.commit_choice(receipt)
    return receipt
