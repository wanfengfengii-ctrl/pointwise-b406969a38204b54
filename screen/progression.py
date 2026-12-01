from screen.rendering import (
    display_text, make_append_event, make_event, reservation_active, visible_suffix,
)
from script.text import BusinessError
from show.lineup import next_line


def apply_evidence(presentation, evidence, remaining=None):
    line_id = evidence['line_id']
    progress = presentation['lines'].get(line_id)
    if progress is None:
        presentation['lines'][line_id] = {
            'started': False,
            'ended': False,
            'text': '',
            'evidence': evidence,
            'remaining': remaining,
        }
        return True

    previous = progress['evidence']
    if evidence['order'] < previous['order']:
        return False
    if evidence['order'] == previous['order']:
        if evidence != previous:
            raise BusinessError(409, 'invalid_delivery', 'evidence order is already bound to another delivery')
        return False

    if not evidence['text'].startswith(previous['text']):
        raise BusinessError(409, 'invalid_delivery', 'confirmed text conflicts with previously accepted evidence')
    if previous['final'] and (not evidence['final'] or evidence['text'] != previous['text']):
        raise BusinessError(409, 'invalid_delivery', 'delivery conflicts with an established line ending')
    progress['evidence'] = evidence
    progress['remaining'] = remaining
    return True


def advance_lineup(presentation, lineup):
    events = []
    while presentation['active_line'] is not None:
        line_id = presentation['active_line']
        progress = presentation['lines'].get(line_id)
        if progress is None:
            break
        evidence = progress['evidence']
        if not progress['started']:
            progress['started'] = True
            presentation['screen_line'] = line_id
            events.append(make_event('start', evidence))

        display = display_text(presentation, line_id, progress)
        suffix = visible_suffix(progress['text'], display)
        if suffix:
            progress['text'] = display
            events.append(make_append_event(suffix, evidence))
        if not evidence['final'] or reservation_active(presentation, line_id):
            break

        progress['ended'] = True
        events.append(make_event('end', evidence))
        presentation['active_line'] = next_line(lineup, line_id)
    return events


def join_tail_line(presentation, lineup):
    ticket = presentation['tail']
    line_id = ticket['line_id']
    progress = presentation['lines'][line_id]
    evidence = progress['evidence']
    full = evidence['text']
    events = [{
        'kind': 'join',
        'line_id': line_id,
        'source': {'kind': 'tail', 'tail_id': ticket['tail_id']},
        'text': full,
    }]
    progress['text'] = full
    progress['ended'] = True
    events.append(make_event('end', evidence))
    presentation['active_line'] = next_line(lineup, line_id)
    events.extend(advance_lineup(presentation, lineup))
    return events
