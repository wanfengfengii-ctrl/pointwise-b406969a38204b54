from script.text import BusinessError


def build_lineup(release):
    return [line['id'] for line in release['lines']]


def require_line(lineup, line_id):
    try:
        return lineup.index(line_id)
    except ValueError:
        raise BusinessError(404, 'line_not_found', 'line is not in the frozen lineup') from None


def next_line(lineup, current=None):
    position = 0 if current is None else require_line(lineup, current) + 1
    return lineup[position] if position < len(lineup) else None
