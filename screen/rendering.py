from script.text import BusinessError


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
