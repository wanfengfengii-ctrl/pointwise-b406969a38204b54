from script.text import BusinessError, invalid_field, normalize_caption, require_identifier


def save_draft(repository, draft_id, document):
    if not isinstance(document, dict):
        raise invalid_field('draft', 'expected a draft object')
    repository.save_draft(draft_id, document)
    return {'draft_id': draft_id}


def load_draft(repository, draft_id):
    document = repository.load_draft(draft_id)
    if document is None:
        raise BusinessError(404, 'draft_not_found', 'draft does not exist')
    return {'draft_id': draft_id, 'draft': document}


def _nonempty_list(value, field):
    if not isinstance(value, list) or not value:
        raise invalid_field(field, 'expected a nonempty array')
    return value


def _unique_id(item, field, seen):
    if not isinstance(item, dict):
        raise invalid_field(field, 'expected an object')
    identifier = require_identifier(item.get('id'), f'{field}.id')
    if identifier in seen:
        raise invalid_field(f'{field}.id', 'identifier is already used in this sequence')
    seen.add(identifier)
    return identifier


def validate_draft(document):
    validated = []
    line_ids = set()
    for position, line in enumerate(_nonempty_list(document.get('lines'), 'lines')):
        field = f'lines[{position}]'
        line_id = _unique_id(line, field, line_ids)
        candidates = []
        candidate_ids = set()
        entries = _nonempty_list(line.get('candidates'), f'{field}.candidates')
        for slot, entry in enumerate(entries):
            candidate_field = f'{field}.candidates[{slot}]'
            candidate_id = _unique_id(entry, candidate_field, candidate_ids)
            body = normalize_caption(entry.get('body'), f'{candidate_field}.body')
            candidates.append({'id': candidate_id, 'body': body})
        validated.append({
            'id': line_id,
            'candidates': candidates,
            'cues': line.get('cues', {}),
        })
    return validated
