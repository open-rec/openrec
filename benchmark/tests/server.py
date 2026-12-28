"""Loopback item API for driver tests."""

import json
from http.server import BaseHTTPRequestHandler


def response(items):
    return json.dumps({"code": 200, "status": True, "data": {"results": items}}).encode()


class LocalHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def send(self, body):
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            self.send(b'{"status":"ok","mode":"cluster","rec_server":"ready"}')
        elif self.path == "/ready":
            self.send(b'{"ready":true,"warmedRoutes":["item:default"]}')
        elif self.path == "/actuator/prometheus":
            n = len(self.server.requests)
            self.send((f'openrec_graph_executions_total{{target="item",ab="default"}} {n}\n'
                       f'openrec_graph_node_executions_total{{target="item",node="NewNode",'
                       f'status="TIMED_OUT"}} {int(n > 0)}\n').encode())
        else:
            self.send(b"")

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        self.server.requests.append((self.path, body["requestId"]))
        item = {"id": "item_5", "score": 0.25, "rankScore": 0.0}
        if body["requestId"] == "benchmark-2":
            item.pop("rankScore")
        self.send(response([item]))
