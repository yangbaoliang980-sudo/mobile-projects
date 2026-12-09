"""Start the isolated S03 battle using the preserved P19/P14/P15 host."""
import argparse
import json
from pathlib import Path
import secrets
import sys
import webbrowser
from http.server import ThreadingHTTPServer
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "vendor/P19_BattleHUD_V0.1/tests/battle_ui_unit"))
from fixture_host import Handler
from training_fixture import GameFixture
from projection import project

FILES = {
    "/": ("web/index.html", "text/html; charset=utf-8"),
    "/s03/app.mjs": ("web/app.mjs", "text/javascript; charset=utf-8"),
    "/s03/overlay.mjs": ("web/overlay.mjs", "text/javascript; charset=utf-8"),
    "/s03/effects.css": ("web/effects.css", "text/css; charset=utf-8"),
    "/s03/mark.svg": ("web/mark.svg", "image/svg+xml"),
    "/favicon.ico": ("web/mark.svg", "image/svg+xml"),
    "/s03/avatar.png": ("art/candidate_a_avatar_512.png", "image/png"),
}

class GameHandler(Handler):
    def do_GET(self):
        route = FILES.get(urlsplit(self.path).path)
        if route is None:
            return super().do_GET()
        if self.trusted_request():
            file, mime = route
            self.send(200, (ROOT / file).read_bytes(), mime)

    def do_POST(self):
        if urlsplit(self.path).path != "/s03/presentation":
            return super().do_POST()
        if not self.trusted_request(mutation=True):
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 65536:
                raise ValueError("invalid size")
            request = json.loads(self.rfile.read(size))
            # Only immutable, already committed batches cross this boundary.
            result = project(self.server.fixture.core.committed_batches(), request)
        except (KeyError, TypeError, ValueError, IndexError) as error:
            self.send(400, {"code": "PRESENTATION_REJECTED", "detail": str(error)})
            return
        self.send(200, result)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), GameHandler) as server:
        server.daemon_threads = True
        server.fixture = GameFixture()
        server.token = secrets.token_urlsafe(32)
        url = f"http://127.0.0.1:{server.server_port}"
        print(json.dumps({"status": "READY", "url": url, "scope": "S03_ISOLATED_BATTLE"}), flush=True)
        if args.open:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass

if __name__ == "__main__":
    main()

