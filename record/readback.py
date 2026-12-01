from script.text import BusinessError


def read(archive, seal_id):
    sealed = archive.find_seal(seal_id)
    if sealed is None:
        raise BusinessError(404, 'record_not_found', 'no sealed record exists for this identifier')
    return sealed['record']
