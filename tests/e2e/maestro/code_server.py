"""Serve the newest dev sign-in code from the test server's log, for the Maestro sign-in flow.

    python tests/e2e/maestro/code_server.py --log /tmp/irl-e2e-api.log --phone +919800000001

GET http://127.0.0.1:8766/ returns the 6 digits, or 404 while there is none. Test use only.
"""

import argparse
import re
from http.server import BaseHTTPRequestHandler, HTTPServer


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--log", required=True)
    p.add_argument("--phone", default="+919800000001")
    p.add_argument("--port", type=int, default=8766)
    args = p.parse_args()
    pattern = re.compile(re.escape(args.phone) + r": (\d{6}) is your irl\. sign-in code")

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            with open(args.log, encoding="utf8", errors="replace") as f:
                codes = pattern.findall(f.read())
            if not codes:
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.end_headers()
            self.wfile.write(codes[-1].encode())

        def log_message(self, *a):
            pass

    HTTPServer(("0.0.0.0", args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
