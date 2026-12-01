from unicodedata import normalize


class BusinessError(Exception):
    def __init__(self, status, code, reason, field=None):
        super().__init__(reason)
        self.status = status
        self.code = code
        self.reason = reason
        self.field = field


class PartialResponse:
    """A successful response that must be answered with a non-200 status."""

    def __init__(self, status, document):
        self.status = status
        self.document = document


def invalid_field(field, reason):
    return BusinessError(422, 'invalid_field', reason, field)


def _has_surrogate(text):
    return any(0xD800 <= ord(character) <= 0xDFFF for character in text)


def require_identifier(value, field):
    if not isinstance(value, str) or not value or value.strip() != value:
        raise invalid_field(field, 'expected a nonempty identifier without edge whitespace')
    if _has_surrogate(value):
        raise invalid_field(field, 'identifier must contain valid Unicode characters')
    return value


def normalize_caption(value, field='body'):
    if not isinstance(value, str):
        raise invalid_field(field, 'expected a caption string')
    if _has_surrogate(value):
        raise invalid_field(field, 'caption must contain valid Unicode characters')
    return normalize('NFC', value)


def common_prefix(bodies):
    if not bodies:
        raise ValueError('at least one caption is required')
    first = bodies[0]
    for index, column in enumerate(zip(*bodies)):
        if any(character != column[0] for character in column[1:]):
            return first[:index]
    return first[:min(map(len, bodies))]
