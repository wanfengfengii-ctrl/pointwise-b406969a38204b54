from show.opening import load_performance


def _line_view(presentation, line_id):
    progress = presentation['lines'].get(line_id)
    if progress is None:
        return {'line_id': line_id, 'status': 'waiting', 'text': '', 'order': None}
    if progress['ended']:
        status = 'ended'
    elif progress['started']:
        status = 'reading'
    else:
        status = 'queued'
    return {
        'line_id': line_id,
        'status': status,
        'text': progress['text'],
        'order': progress['evidence']['order'],
    }


def project_view(performance, snapshot):
    presentation = snapshot['presentation']
    lines = [_line_view(presentation, line_id) for line_id in performance['lineup']]
    ticket = presentation.get('tail')
    if ticket is not None and ticket['shown'] and not ticket['joined']:
        for entry in lines:
            if entry['line_id'] == ticket['line_id']:
                entry['tail'] = ticket['text']
                break
    screen_line = presentation['screen_line']
    screen = None
    if screen_line is not None:
        progress = presentation['lines'][screen_line]
        screen = {'line_id': screen_line, 'text': progress['text'], 'ended': progress['ended']}
    return {
        'show_id': performance['show_id'],
        'release_id': performance['release_id'],
        'station': performance['station'],
        'show_status': performance['status'],
        'screen': screen,
        'active_line': presentation['active_line'],
        'queued': [line['line_id'] for line in lines if line['status'] == 'queued'],
        'lines': lines,
        'events': snapshot['events'],
    }


def view(connection, ledger, show_id):
    performance = load_performance(connection, show_id)
    snapshot = ledger.read_playback_snapshot(show_id, performance['lineup'])
    return project_view(performance, snapshot)
