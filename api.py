"""Local-only REST demo. Pass synthetic data only."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from clinic import simulate
from appointment import appointment


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        code, body = appointment(self.path, self.headers.get("Authorization"))
        self.reply(code, body, "application/fhir+json")

    def reply(self, code, payload, mime="application/json"):
        data = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        if code == 401:
            self.send_header("WWW-Authenticate", "Bearer")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        if self.path != "/evaluate":
            return self.reply(404, {"error": "unknown endpoint"})
        if self.headers.get_content_type() != "application/json":
            return self.reply(415, {"error": "use application/json"})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if size < 1 or size > 8192:
                return self.reply(413, {"error": "body must be 1-8192 bytes"})
            data = json.loads(self.rfile.read(size).decode("utf-8"))
        except (ValueError, RecursionError):
            return self.reply(400, {"error": "invalid JSON"})
        fields = {"text": str, "slot": str, "record": str, "verified": bool}
        if (not isinstance(data, dict) or "text" not in data or
                any(type(v) is not fields.get(k) for k, v in data.items())):
            return self.reply(422, {"error": "invalid fields or types"})
        return self.reply(200, {"action": simulate(**data)})


def server(port=8765):
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    with server() as app:
        print("POST http://127.0.0.1:8765/evaluate")
        app.serve_forever()
