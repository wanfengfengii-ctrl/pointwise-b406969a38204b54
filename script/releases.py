from script.cues import build_cue_index
from script.drafts import load_draft, validate_draft
from script.text import BusinessError


def release_script(repository, draft_id):
    draft = load_draft(repository, draft_id)['draft']
    lines = validate_draft(draft)
    for position, line in enumerate(lines):
        ids = {candidate['id'] for candidate in line['candidates']}
        line['cues'] = build_cue_index(line['cues'], ids, f'lines[{position}].cues')
    release_id = repository.insert_release(draft_id, {'lines': lines})
    return {'release_id': release_id, 'lineup': [line['id'] for line in lines]}


def load_release(repository, release_id):
    release = repository.load_release(release_id)
    if release is None:
        raise BusinessError(404, 'release_not_found', 'frozen revision does not exist')
    return release
