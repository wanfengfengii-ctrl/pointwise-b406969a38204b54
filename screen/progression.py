from screen.rendering import make_append_event, make_event, visible_suffix
from script.text import BusinessError
from show.lineup import next_line


def apply_evidence(presentation, evidence):
    line_id = evidence['line_id']
    progress = presentation['lines'].get(line_id)
    if progress is None:
        presentation['lines'][line_id] = {
            'started': False,
            'ended': False,
            'text': '',
            'evidence': evidence,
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

        suffix = visible_suffix(progress['text'], evidence['text'])
        if suffix:
            progress['text'] = evidence['text']
            events.append(make_append_event(suffix, evidence))
        if not evidence['final']:
            break

        progress['ended'] = True
        events.append(make_event('end', evidence))
        presentation['active_line'] = next_line(lineup, line_id)
    return events
