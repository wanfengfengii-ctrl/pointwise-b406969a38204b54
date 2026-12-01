from itertools import groupby

from record.attribution import missing_evidence, resolve_close_origin, resolve_event_origin


def _expected_actions(visible, started, packet):
    if not packet['text'].startswith(visible):
        raise missing_evidence('source would retract earlier displayed characters')
    actions = []
    if not started:
        actions.append(('start', None))
    addition = packet['text'][len(visible):]
    if addition:
        actions.append(('append', addition))
    if packet['final']:
        actions.append(('end', None))
    return actions


def _require_complete_sequence(snapshot, through):
    events = snapshot['events']
    if len(events) != through or snapshot['presentation']['last_seq'] != through:
        raise missing_evidence('screen event count differs from the close boundary')
    for expected, event in enumerate(events, 1):
        if event.get('seq') != expected:
            raise missing_evidence('screen event sequence has a gap')


def reconcile_playback(repository, journal, ledger, performance, receipt):
    close_origin = resolve_close_origin(performance, receipt)
    lineup = performance['lineup']
    snapshot = ledger.read_playback_snapshot(performance['show_id'], lineup)
    _require_complete_sequence(snapshot, close_origin['through'])
    lines = []
    attributed = []
    visible = ''
    previous_order = -1
    groups = groupby(snapshot['events'], lambda event: (event.get('line_id'), event.get('order')))
    for (line_id, order), members in groups:
        if len(lines) >= len(lineup) or line_id != lineup[len(lines)]:
            raise missing_evidence('a line displayed before its predecessor ended')
        if type(order) is not int or order <= previous_order:
            raise missing_evidence('a line displayed from evidence out of order')
        events = list(members)
        origin, packet = resolve_event_origin(repository, journal, performance, events[0])
        actions = _expected_actions(visible, previous_order >= 0, packet)
        if [(event.get('kind'), event.get('text')) for event in events] != actions:
            raise missing_evidence('actual display actions disagree with the cited original delivery')
        if any(event.get('source') != packet['source'] for event in events):
            raise missing_evidence('display actions in one evidence commit disagree on their source')
        attributed.extend({**event, 'origin': origin} for event in events)
        visible = packet['text']
        previous_order = order
        if packet['final']:
            progress = snapshot['presentation']['lines'].get(line_id)
            if progress is None or not progress['ended'] or progress['text'] != visible:
                raise missing_evidence('line event history differs from its stored display state')
            lines.append({'line_id': line_id, 'text': visible})
            visible = ''
            previous_order = -1

    if len(lines) != len(lineup) or snapshot['presentation']['active_line'] is not None:
        raise missing_evidence('event history does not finish the frozen lineup')
    return {'close': close_origin, 'lines': lines, 'events': attributed}
