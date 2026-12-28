"""Internal HTTP provider for synthetic data. The only control channel is docker exec."""

import json
import time
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

calls = Counter()
lock = Lock()
state = Path("/tmp/mode")


class Provider(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def reply(self, status, data, drip=False):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if drip:
            for _ in range(10):
                self.wfile.write(body[:1])
                body = body[1:]
                time.sleep(0.55)
        self.wfile.write(body)

    def dispatch(self):
        mode = state.read_text() if state.exists() else "healthy"
        path = self.path.split("?")[0]
        provider = path.split("/")[1]
        if provider == "stats":
            with lock:
                return self.reply(200, dict(calls))
        with lock:
            calls[provider] += 1
        if provider == "auth":
            return self.reply(503 if mode == "auth" else 200, {})
        if provider == "chat":
            if mode == "slow_chat":
                time.sleep(7)
            return self.reply(
                429 if mode == "quota" else 200,
                {"choices": [{"message": {"content": "ok"}}]},
            )
        if provider != "route":
            return self.reply(404, {})
        a, b, c, d = map(float, path.split("/")[2].replace(":", ",").split(","))
        if mode == "slow":
            time.sleep(3)
            return self.reply(504, {})
        if mode == "partial" and c in (10.779, 10.771):
            return self.reply(200, {"routes": []})
        points = [dict(latitude=x, longitude=y) for x, y in [(a, b), (a, d), (c, d)]]
        self.reply(200, {"routes": [{"legs": [{"points": points}]}]}, mode == "drip")

    def do_GET(self):
        try:
            self.dispatch()
        except (BrokenPipeError, ConnectionResetError):
            pass

    do_POST = do_GET


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8080), Provider).serve_forever()
