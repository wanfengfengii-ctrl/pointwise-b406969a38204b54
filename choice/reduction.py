from script.text import BusinessError


def initial_candidates(line):
    return [candidate['id'] for candidate in line['candidates']]


def reduce_candidates(current, allowed):
    allowed_ids = set(allowed)
    remaining = [candidate for candidate in current if candidate in allowed_ids]
    if not remaining:
        raise BusinessError(409, 'no_candidates', 'cue conflicts with the choices already accepted')
    return remaining
