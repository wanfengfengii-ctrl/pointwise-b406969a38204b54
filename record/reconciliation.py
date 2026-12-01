from itertools import groupby

from record.attribution import (
    missing_evidence, resolve_close_origin, resolve_event_details, resolve_event_origin,
)
from screen.rendering import constrained_text, possible_bodies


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


def _check_stored_progress(presentation, line_id, visible):
    progress = presentation['lines'].get(line_id)
    if progress is None or not progress['ended'] or progress['text'] != visible:
        raise missing_evidence('line event history differs from its stored display state')


def _reconcile_normal_line(repository, journal, performance, presentation, line_id, events):
    visible = ''
    previous_order = -1
    attributed = []
    final_text = None
    for order, members in groupby(events, lambda event: event.get('order')):
        if final_text is not None:
            raise missing_evidence('events continue after the line ended')
        if type(order) is not int or order <= previous_order:
            raise missing_evidence('a line displayed from evidence out of order')
        members = list(members)
        origin, packet = resolve_event_origin(repository, journal, performance, members[0])
        actions = _expected_actions(visible, previous_order >= 0, packet)
        if [(event.get('kind'), event.get('text')) for event in members] != actions:
            raise missing_evidence('actual display actions disagree with the cited original delivery')
        if any(event.get('source') != packet['source'] for event in members):
            raise missing_evidence('display actions in one evidence commit disagree on their source')
        attributed.extend({**event, 'origin': origin} for event in members)
        visible = packet['text']
        previous_order = order
        if packet['final']:
            _check_stored_progress(presentation, line_id, visible)
            final_text = visible
    if final_text is None:
        raise missing_evidence('event history does not finish the line')
    return final_text, attributed


def _tail_origin(performance, ticket, kind='tail', operation_id=None):
    origin = {
        'kind': kind,
        'tail_id': ticket['tail_id'],
        'show_id': performance['show_id'],
        'release_id': performance['release_id'],
        'line_id': ticket['line_id'],
    }
    if operation_id is not None:
        origin['operation_id'] = operation_id
    return origin


def _reconcile_tail_line(repository, journal, performance, presentation, ticket, events):
    line_id = ticket['line_id']
    tail_source = {'kind': 'tail', 'tail_id': ticket['tail_id']}
    remaining = list(ticket['bodies'])
    visible = ''
    started = False
    shown = False
    joined = False
    ended = False
    previous_order = -1
    final_packet = None
    final_origin = None
    attributed = []
    index = 0
    while index < len(events):
        event = events[index]
        if ended:
            raise missing_evidence('events continue after the line ended')
        kind = event.get('kind')
        if kind in ('start', 'append'):
            order = event.get('order')
            if type(order) is not int or order <= previous_order:
                raise missing_evidence('a line displayed from evidence out of order')
            group = []
            while (index < len(events) and events[index].get('kind') in ('start', 'append')
                   and events[index].get('order') == order):
                group.append(events[index])
                index += 1
            origin, packet, remaining = resolve_event_details(
                repository, journal, performance, group[0])
            if ticket['policy'] == 'issue' or shown:
                display = constrained_text(ticket, remaining, packet['text'])
            else:
                display = packet['text']
            if not display.startswith(visible):
                raise missing_evidence('source would retract earlier displayed characters')
            expected = []
            if not started:
                expected.append(('start', None))
            addition = display[len(visible):]
            if addition:
                expected.append(('append', addition))
            if [(item.get('kind'), item.get('text')) for item in group] != expected:
                raise missing_evidence('actual display actions disagree with the cited original delivery')
            if any(item.get('source') != packet['source'] for item in group):
                raise missing_evidence('display actions in one evidence commit disagree on their source')
            attributed.extend({**item, 'origin': origin} for item in group)
            visible = display
            started = True
            previous_order = order
            if packet['final']:
                final_packet = packet
                final_origin = origin
        elif kind == 'tail':
            if not started or shown or joined:
                raise missing_evidence('preview lit out of turn')
            if event.get('source') != tail_source or event.get('text') != ticket['text']:
                raise missing_evidence('preview event does not match the issued ticket')
            if ticket['policy'] == 'display':
                bound = min(len(body) - ticket['k'] for body in possible_bodies(ticket, remaining))
                if len(visible) > bound:
                    raise missing_evidence('displayed text already occupied the tail position')
            shown = True
            attributed.append({**event, 'origin': _tail_origin(performance, ticket)})
            index += 1
        elif kind == 'join':
            if not shown or joined or final_packet is None:
                raise missing_evidence('join arrived before its requirements')
            full = final_packet['text']
            if visible + ticket['text'] != full:
                raise missing_evidence('joined sentence does not assemble each displayed position once')
            if event.get('source') != tail_source or event.get('text') != full:
                raise missing_evidence('join event does not match the issued ticket')
            operation_id = final_packet['source'].get('operation_id')
            if ticket.get('join_operation_id') != operation_id:
                raise missing_evidence('join cites a different final choice')
            joined = True
            visible = full
            attributed.append({**event, 'origin': _tail_origin(
                performance, ticket, 'join', operation_id)})
            index += 1
        elif kind == 'end':
            if not joined:
                raise missing_evidence('tail line ended without its join')
            if event.get('source') != final_packet['source'] or event.get('order') != final_packet['order']:
                raise missing_evidence('end event does not match the final choice')
            ended = True
            attributed.append({**event, 'origin': final_origin})
            index += 1
        else:
            raise missing_evidence('event kind is not reconcilable')
    if not (started and shown and joined and ended):
        raise missing_evidence('tail line did not complete its preview flow')
    _check_stored_progress(presentation, line_id, visible)
    return visible, attributed


def reconcile_playback(repository, journal, ledger, performance, receipt):
    close_origin = resolve_close_origin(performance, receipt)
    lineup = performance['lineup']
    snapshot = ledger.read_playback_snapshot(performance['show_id'], lineup)
    _require_complete_sequence(snapshot, close_origin['through'])
    presentation = snapshot['presentation']
    ticket = presentation.get('tail')
    lines = []
    attributed = []
    for line_id, members in groupby(snapshot['events'], lambda event: event.get('line_id')):
        if len(lines) >= len(lineup) or line_id != lineup[len(lines)]:
            raise missing_evidence('a line displayed before its predecessor ended')
        events = list(members)
        if (ticket is not None and ticket['line_id'] == line_id
                and any(event.get('kind') in ('tail', 'join') for event in events)):
            text, line_attributed = _reconcile_tail_line(
                repository, journal, performance, presentation, ticket, events)
        else:
            text, line_attributed = _reconcile_normal_line(
                repository, journal, performance, presentation, line_id, events)
        lines.append({'line_id': line_id, 'text': text})
        attributed.extend(line_attributed)
    if len(lines) != len(lineup) or presentation['active_line'] is not None:
        raise missing_evidence('event history does not finish the frozen lineup')
    return {'close': close_origin, 'lines': lines, 'events': attributed}
