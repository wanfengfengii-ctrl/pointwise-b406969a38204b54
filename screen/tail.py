from choice.reduction import initial_candidates
from screen.progression import join_tail_line
from screen.rendering import possible_bodies
from script.releases import load_release
from script.repository import transaction
from script.text import BusinessError, PartialResponse, common_prefix, invalid_field
from show.lineup import require_line
from show.opening import load_performance

# The theatre announces one uniform reservation policy for every show.
POLICY = 'display'


def _ticket_response(ticket):
    return {'tail_id': ticket['tail_id'], 'policy': ticket['policy'], 'delivery': ticket['delivery']}


def issue_tail(editor, repository, journal, ledger, show_id, line_id, request_id, k):
    if type(k) is not int or k < 1:
        raise invalid_field('k', 'expected a positive integer')
    performance = load_performance(editor, show_id)
    position = require_line(performance['lineup'], line_id)
    with transaction(ledger.connection):
        presentation = ledger.load_presentation(show_id, performance['lineup'])
        existing = presentation.get('tail')
        if existing is not None:
            if (existing['request_id'] == request_id and existing['line_id'] == line_id
                    and existing['k'] == k):
                return _ticket_response(existing)
            raise BusinessError(409, 'tail_conflict', 'this show already holds a tail preview')
        if performance['status'] != 'open':
            raise BusinessError(409, 'show_closed', 'a closed show accepts no tail preview')
        progress = presentation['lines'].get(line_id)
        if progress is None or not progress['started'] or progress['ended']:
            raise BusinessError(409, 'line_not_current', 'tail preview requires the current open line')
        line = load_release(repository, performance['release_id'])['lines'][position]
        head = journal.load_head(show_id, line_id)
        remaining = head['remaining'] if head is not None else initial_candidates(line)
        bodies = {entry['id']: entry['body'] for entry in line['candidates'] if entry['id'] in remaining}
        texts = list(bodies.values())
        if len(set(texts)) < 2:
            raise BusinessError(409, 'tail_ineligible', 'editorial remaining drafts are already settled')
        prefix = common_prefix(texts)
        if any(len(body) - k < len(prefix) for body in texts):
            raise BusinessError(409, 'tail_ineligible', 'tail positions overlap the common opening')
        tails = {body[len(body) - k:] for body in texts}
        if len(tails) != 1:
            raise BusinessError(409, 'tail_ineligible', 'remaining drafts do not share a tail')
        ticket = {
            'tail_id': 'T1',
            'request_id': request_id,
            'line_id': line_id,
            'k': k,
            'policy': POLICY,
            'text': next(iter(tails)),
            'bodies': bodies,
            'delivery': {
                'show_id': show_id,
                'release_id': performance['release_id'],
                'station': performance['station'],
                'line_id': line_id,
                'source': {'kind': 'tail', 'tail_id': 'T1'},
            },
            'shown': False,
            'joined': False,
            'join_request_id': None,
            'join_operation_id': None,
            'join_seq': None,
        }
        presentation['tail'] = ticket
        ledger.commit_presentation(show_id, presentation, [])
    return _ticket_response(ticket)


def get_tail_delivery(editor, ledger, show_id, tail_id):
    performance = load_performance(editor, show_id)
    presentation = ledger.load_presentation(show_id, performance['lineup'])
    ticket = presentation.get('tail')
    if ticket is None or ticket['tail_id'] != tail_id:
        raise BusinessError(404, 'tail_not_found', 'tail preview does not exist')
    return ticket['delivery']


def accept_tail(presentation, evidence):
    ticket = presentation.get('tail')
    if ticket is None or ticket['tail_id'] != evidence['source'].get('tail_id'):
        raise BusinessError(409, 'invalid_delivery', 'delivery does not match an issued original')
    if ticket['shown']:
        return []
    progress = presentation['lines'][ticket['line_id']]
    if progress['ended']:
        raise BusinessError(409, 'tail_ineligible', 'the line already ended without the preview')
    if ticket['policy'] == 'display':
        possible = possible_bodies(ticket, progress.get('remaining'))
        if any(len(progress['text']) > len(body) - ticket['k'] for body in possible):
            raise BusinessError(409, 'tail_conflict', 'displayed text already occupies the tail position')
    ticket['shown'] = True
    return [{
        'kind': 'tail',
        'line_id': ticket['line_id'],
        'source': {'kind': 'tail', 'tail_id': ticket['tail_id']},
        'text': ticket['text'],
    }]


def join_tail(editor, ledger, show_id, tail_id, request_id):
    performance = load_performance(editor, show_id)
    with transaction(ledger.connection):
        presentation = ledger.load_presentation(show_id, performance['lineup'])
        ticket = presentation.get('tail')
        if ticket is None or ticket['tail_id'] != tail_id:
            raise BusinessError(404, 'tail_not_found', 'tail preview does not exist')
        if ticket['joined']:
            if ticket['join_request_id'] == request_id:
                return {'tail_id': tail_id, 'join_event_seq': ticket['join_seq']}
            raise BusinessError(409, 'join_conflict', 'join already settled under another request')
        progress = presentation['lines'][ticket['line_id']]
        if progress['ended']:
            raise BusinessError(409, 'tail_ineligible', 'the line ended before the preview lit up')
        missing = []
        if not ticket['shown']:
            missing.append('tail')
        if not progress['evidence']['final']:
            missing.append('final')
        if missing:
            return PartialResponse(202, {'tail_id': tail_id, 'missing': missing})
        ticket['joined'] = True
        ticket['join_request_id'] = request_id
        ticket['join_operation_id'] = progress['evidence']['source'].get('operation_id')
        ticket['join_seq'] = presentation['last_seq'] + 1
        events = join_tail_line(presentation, performance['lineup'])
        ledger.commit_presentation(show_id, presentation, events)
    return {'tail_id': tail_id, 'join_event_seq': ticket['join_seq']}


def lookup_tail(editor, ledger, show_id, tail_id):
    performance = load_performance(editor, show_id)
    snapshot = ledger.read_playback_snapshot(show_id, performance['lineup'])
    presentation = snapshot['presentation']
    ticket = presentation.get('tail')
    if ticket is None or ticket['tail_id'] != tail_id:
        raise BusinessError(404, 'tail_not_found', 'tail preview does not exist')
    tail_seq = None
    join_seq = None
    for event in snapshot['events']:
        source = event.get('source') or {}
        if source.get('tail_id') != tail_id:
            continue
        if event['kind'] == 'tail':
            tail_seq = event['seq']
        elif event['kind'] == 'join':
            join_seq = event['seq']
    if ticket['joined']:
        status = 'joined'
    elif ticket['shown']:
        status = 'shown'
    else:
        progress = presentation['lines'].get(ticket['line_id'])
        status = 'ineligible' if progress is not None and progress['ended'] else 'issued'
    return {
        'tail_id': tail_id,
        'policy': ticket['policy'],
        'status': status,
        'tail_event_seq': tail_seq,
        'join_event_seq': join_seq,
    }
