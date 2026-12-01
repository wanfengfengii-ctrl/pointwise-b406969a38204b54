from script.text import BusinessError


def tail_ticket(presentation, line_id):
    ticket = presentation.get('tail')
    if ticket is None or ticket['line_id'] != line_id:
        return None
    return ticket


def reservation_active(presentation, line_id):
    ticket = tail_ticket(presentation, line_id)
    if ticket is None or ticket['joined']:
        return False
    return ticket['policy'] == 'issue' or ticket['shown']


def possible_bodies(ticket, remaining):
    bodies = ticket['bodies']
    if remaining is None:
        remaining = list(bodies)
    return [bodies[candidate] for candidate in remaining if candidate in bodies]


def constrained_text(ticket, remaining, text):
    bound = min(len(body) - ticket['k'] for body in possible_bodies(ticket, remaining))
    return text[:max(0, min(len(text), bound))]


def display_text(presentation, line_id, progress):
    text = progress['evidence']['text']
    if not reservation_active(presentation, line_id):
        return text
    return constrained_text(presentation['tail'], progress.get('remaining'), text)


def visible_suffix(previous, confirmed):
    if not confirmed.startswith(previous):
        raise BusinessError(409, 'invalid_delivery', 'delivery would retract displayed text')
    return confirmed[len(previous):]


def make_event(kind, evidence):
    return {
        'kind': kind,
        'line_id': evidence['line_id'],
        'order': evidence['order'],
        'source': evidence['source'],
    }


def make_append_event(suffix, evidence):
    if not suffix:
        raise ValueError('a display append must contain text')
    return {**make_event('append', evidence), 'text': suffix}
