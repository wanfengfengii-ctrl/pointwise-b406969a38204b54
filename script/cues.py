from script.text import BusinessError, invalid_field, require_identifier


def build_cue_index(cues, candidate_ids, field):
    if not isinstance(cues, dict):
        raise invalid_field(field, 'expected an object mapping cues to candidates')
    index = {}
    for cue, allowed in cues.items():
        cue_field = f'{field}[{cue}]'
        require_identifier(cue, field)
        if not isinstance(allowed, list) or not allowed:
            raise invalid_field(cue_field, 'cue must allow at least one candidate')
        seen = set()
        for slot, candidate in enumerate(allowed):
            member_field = f'{cue_field}[{slot}]'
            require_identifier(candidate, member_field)
            if candidate not in candidate_ids:
                raise invalid_field(member_field, 'candidate is not defined in this line')
            if candidate in seen:
                raise invalid_field(member_field, 'candidate is duplicated in this cue')
            seen.add(candidate)
        index[cue] = allowed
    return index


def lookup_cue_candidates(line, cue):
    if cue not in line['cues']:
        raise BusinessError(404, 'cue_not_found', 'cue is not defined in this line')
    return line['cues'][cue]
