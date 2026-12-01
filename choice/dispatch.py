from choice.reduction import initial_candidates
from script.text import common_prefix


def _delivery(performance, line, remaining, order, source):
    wanted = set(remaining)
    bodies = [entry['body'] for entry in line['candidates'] if entry['id'] in wanted]
    text = common_prefix(bodies)
    return {
        'show_id': performance['show_id'],
        'release_id': performance['release_id'],
        'station': performance['station'],
        'line_id': line['id'],
        'order': order,
        'source': source,
        'text': text,
        'final': all(body == text for body in bodies),
    }


def make_start_delivery(performance, line):
    return _delivery(performance, line, initial_candidates(line), 0, {'kind': 'start'})


def make_choice_delivery(performance, line, remaining, order, operation_id):
    source = {'kind': 'choice', 'operation_id': operation_id}
    return _delivery(performance, line, remaining, order, source)
