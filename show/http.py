import argparse
import json
import sqlite3
from contextlib import ExitStack, closing, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from choice.admission import choose
from choice.dispatch import make_start_delivery
from choice.journal import ChoiceJournal
from choice.lookup import get_choice_receipt, get_original_delivery
from choice.reduction import initial_candidates
from record.archive import RecordArchive
from record.readback import read
from record.seal import seal
from screen.intake import deliver
from screen.ledger import ScreenLedger
from screen.tail import get_tail_delivery, issue_tail, join_tail, lookup_tail
from screen.view import view
from script.drafts import load_draft, save_draft
from script.releases import load_release, release_script
from script.repository import ScriptRepository, encode, transaction
from script.text import BusinessError, PartialResponse, invalid_field, require_identifier
from show.closing import close_performance
from show.lineup import require_line
from show.opening import initialize_performances, load_performance, open_performance
from show.stations import active_assignment, initialize_stations


ROUTES = {
    ('GET', '/draft'): ('draft_id',),
    ('POST', '/draft'): ('draft_id', 'draft'),
    ('POST', '/release'): ('draft_id',),
    ('POST', '/open'): ('show_id', 'release_id', 'station'),
    ('GET', '/start'): ('show_id', 'line_id'),
    ('POST', '/choose'): ('show_id', 'line_id', 'cue', 'operation_id'),
    ('GET', '/choice'): ('show_id', 'operation_id'),
    ('GET', '/original'): ('show_id', 'operation_id'),
    ('POST', '/deliver'): ('station', 'delivery'),
    ('POST', '/tail'): ('show_id', 'line_id', 'request_id', 'k'),
    ('GET', '/tail'): ('show_id', 'tail_id'),
    ('POST', '/tail/join'): ('show_id', 'tail_id', 'request_id'),
    ('GET', '/view'): ('show_id',),
    ('POST', '/close'): ('show_id',),
    ('POST', '/seal'): ('show_id', 'seal_id'),
    ('GET', '/read'): ('seal_id',),
}


@contextmanager
def _databases(directory):
    with ExitStack() as stack:
        connections = []
        for name in ('editorial.sqlite3', 'screen.sqlite3', 'records.sqlite3'):
            database = directory / name
            connection = stack.enter_context(closing(sqlite3.connect(database, isolation_level=None)))
            connection.execute('PRAGMA foreign_keys = ON')
            connections.append(connection)
        yield connections


def initialize_data(directory):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    with _databases(directory) as (editor, screen, records):
        ScriptRepository(editor).initialize()
        initialize_performances(editor)
        initialize_stations(editor)
        ChoiceJournal(editor).initialize()
        ScreenLedger(screen).initialize()
        RecordArchive(records).initialize()


def _request_fields(method, path, document):
    fields = ROUTES.get((method, path))
    if fields is None:
        raise BusinessError(404, 'route_not_found', 'request route does not exist')
    if not isinstance(document, dict):
        raise invalid_field('request', 'expected a JSON object')
    for field in fields:
        if field not in document:
            raise invalid_field(field, 'required field is missing')
        if field not in ('draft', 'delivery', 'k'):
            require_identifier(document[field], field)
    extras = document.keys() - set(fields)
    if extras:
        raise invalid_field(min(extras), 'unexpected field')
    return [document[field] for field in fields]


def _start_line(editor, repository, show_id, line_id):
    performance = load_performance(editor, show_id)
    slot = require_line(performance['lineup'], line_id)
    line = load_release(repository, performance['release_id'])['lines'][slot]
    return performance, line


def _start(editor, repository, show_id, line_id):
    performance, line = _start_line(editor, repository, show_id, line_id)
    return make_start_delivery(performance, line)


def _check_original(editor, repository, journal, ledger, submitted):
    remaining = None
    try:
        if not isinstance(submitted, dict) or not isinstance(submitted.get('source'), dict):
            raise ValueError('invalid delivery object')
        show_id = require_identifier(submitted.get('show_id'), 'delivery.show_id')
        source = submitted['source']
        if source.get('kind') == 'start':
            line_id = require_identifier(submitted.get('line_id'), 'delivery.line_id')
            performance, line = _start_line(editor, repository, show_id, line_id)
            original = make_start_delivery(performance, line)
            remaining = initial_candidates(line)
        elif source.get('kind') == 'choice':
            operation_id = require_identifier(source.get('operation_id'), 'delivery.source.operation_id')
            receipt = get_choice_receipt(journal, show_id, operation_id)
            original = receipt['delivery']
            remaining = receipt['remaining']
        elif source.get('kind') == 'tail':
            tail_id = require_identifier(source.get('tail_id'), 'delivery.source.tail_id')
            original = get_tail_delivery(editor, ledger, show_id, tail_id)
        else:
            raise ValueError('unknown source kind')
        if encode(original) != encode(submitted):
            raise ValueError('delivery differs from its source')
    except (BusinessError, ValueError, TypeError) as error:
        raise BusinessError(409, 'invalid_delivery', 'delivery does not match an issued original') from error
    return original, remaining


def handle_request(directory, method, path, document):
    fields = _request_fields(method, path, document)
    with _databases(Path(directory)) as (editor, screen, records):
        repository = ScriptRepository(editor)
        journal = ChoiceJournal(editor)
        ledger = ScreenLedger(screen)
        archive = RecordArchive(records)

        match method, path:
            case 'GET', '/draft':
                return load_draft(repository, *fields)
            case 'POST', '/draft':
                with transaction(editor):
                    return save_draft(repository, *fields)
            case 'POST', '/release':
                with transaction(editor):
                    return release_script(repository, *fields)
            case 'POST', '/open':
                with transaction(editor):
                    return open_performance(editor, repository, *fields)
            case 'GET', '/start':
                return _start(editor, repository, *fields)
            case 'POST', '/choose':
                with transaction(editor):
                    return choose(editor, repository, journal, *fields)
            case 'GET', '/choice':
                return get_choice_receipt(journal, *fields)
            case 'GET', '/original':
                return get_original_delivery(journal, *fields)
            case 'POST', '/deliver':
                station, submitted = fields
                # Hold the assignment stable until the separate screen commit finishes.
                with transaction(editor):
                    original, remaining = _check_original(editor, repository, journal, ledger, submitted)
                    assigned = active_assignment(editor, station)
                    performance = load_performance(editor, assigned) if assigned is not None else None
                    return deliver(ledger, station, performance, original, remaining)
            case 'POST', '/tail':
                with transaction(editor):
                    return issue_tail(editor, repository, journal, ledger, *fields)
            case 'GET', '/tail':
                with transaction(editor, write=False):
                    return lookup_tail(editor, ledger, *fields)
            case 'POST', '/tail/join':
                with transaction(editor):
                    return join_tail(editor, ledger, *fields)
            case 'GET', '/view':
                with transaction(editor, write=False):
                    return view(editor, ledger, *fields)
            case 'POST', '/close':
                with transaction(editor):
                    return close_performance(editor, ledger, *fields)
            case 'POST', '/seal':
                return seal(editor, repository, journal, ledger, archive, *fields)
            case 'GET', '/read':
                return read(archive, *fields)
    raise RuntimeError(f'route has no handler: {method} {path}')


def _reject_constant(value):
    raise ValueError(f'invalid JSON constant: {value}')


def _object_from_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('JSON object contains a duplicate key')
        result[key] = value
    return result


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return

    def _read_document(self, method, query):
        if method == 'GET':
            fields = parse_qs(query, keep_blank_values=True, strict_parsing=True,
                              max_num_fields=16, errors='strict')
            if any(len(values) != 1 for values in fields.values()):
                raise ValueError('query parameters must be unique')
            return {key: values[0] for key, values in fields.items()}
        if query:
            raise ValueError('POST parameters belong in the JSON body')
        if self.headers.get_content_type() != 'application/json':
            raise BusinessError(415, 'content_type', 'expected application/json')
        length = int(self.headers.get('Content-Length', '0'))
        if length < 1:
            raise ValueError('request body is missing')
        if length > 1_048_576:
            raise BusinessError(413, 'request_too_large', 'request body exceeds one MiB')
        raw = self.rfile.read(length)
        if len(raw) != length:
            raise ValueError('request body is incomplete')
        return json.loads(raw.decode('utf-8'), parse_constant=_reject_constant,
                          object_pairs_hook=_object_from_pairs)

    def _respond(self, status, document):
        body = encode(document).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _run(self, method):
        try:
            try:
                url = urlsplit(self.path)
                document = self._read_document(method, url.query)
            except (ValueError, RecursionError) as error:
                raise BusinessError(400, 'invalid_request', str(error)) from error
            result = handle_request(self.server.data_directory, method, url.path, document)
        except BusinessError as error:
            detail = {'code': error.code, 'reason': error.reason}
            if error.field is not None:
                detail['field'] = error.field
            self._respond(error.status, {'error': detail})
        else:
            if isinstance(result, PartialResponse):
                self._respond(result.status, result.document)
            else:
                self._respond(200, result)

    def do_GET(self):
        self._run('GET')

    def do_POST(self):
        self._run('POST')


def serve(directory, port=8765):
    directory = Path(directory).resolve()
    initialize_data(directory)
    server = ThreadingHTTPServer(('127.0.0.1', port), _Handler)
    server.data_directory = directory
    return server


def main(argv=None):
    parser = argparse.ArgumentParser(description='Rongqiao theatre caption service')
    commands = parser.add_subparsers(dest='command', required=True)
    init = commands.add_parser('init', help='initialize the data directory')
    init.add_argument('--data', type=Path, required=True)
    start = commands.add_parser('serve', help='serve JSON requests on loopback')
    start.add_argument('--data', type=Path, required=True)
    start.add_argument('--port', type=int, default=8765)
    arguments = parser.parse_args(argv)
    if arguments.command == 'init':
        initialize_data(arguments.data)
        return 0
    with serve(arguments.data, arguments.port) as server:
        print(f'Listening on http://127.0.0.1:{server.server_port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return 0
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
