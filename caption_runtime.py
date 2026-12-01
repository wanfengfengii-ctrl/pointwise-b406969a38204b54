import argparse
from pathlib import Path

from show.http import _Handler, serve


class RuntimeHandler(_Handler):
    def do_GET(self):
        if self.path == "/healthz":
            self._respond(200, {"ready": True})
            return
        super().do_GET()


def main():
    parser = argparse.ArgumentParser(description="Start the theatre caption API")
    parser.add_argument("host", choices=["127.0.0.1"])
    parser.add_argument("port", type=int)
    args = parser.parse_args()
    with serve(Path(".run"), port=args.port) as server:
        server.RequestHandlerClass = RuntimeHandler
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
