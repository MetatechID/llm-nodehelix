"""A local stand-in for the NodeHelix API.

Response shapes follow https://nodehelix.io/api/v1/openapi.json. The last user
message picks the case.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

API_KEY = "nh_sk_test"
USAGE = {"prompt_tokens": 8, "completion_tokens": 5, "total_tokens": 13}
MODELS = ["deepseek-v4.1-flash", "glm-5.4", "seedream-5.5", "seedance-2.5"]


def text(content):
    if isinstance(content, str):
        return content
    return "".join(part.get("text", "") for part in content)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, status, data):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.server.requests.append((self.path, None))
        if self.path == "/api/v1/models" and self.server.models is not None:
            data = [{"id": i, "object": "model"} for i in self.server.models]
            self.send(200, {"object": "list", "data": data})
        else:
            self.send(503, {"detail": "Unavailable"})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        self.server.requests.append((self.path, body))
        if self.headers["authorization"] != f"Bearer {API_KEY}":
            self.send(401, {"detail": "Invalid or revoked API key"})
        elif self.path != "/api/v1/chat/completions":
            self.send(404, {"detail": "Not Found"})
        else:
            self.chat(body)

    def chat(self, body):
        messages = body["messages"]
        users = [m for m in messages if m["role"] == "user"]
        last = text(users[-1]["content"])
        if last == "no balance":
            return self.send(402, {"detail": "Insufficient balance"})
        if last == "invalid":
            detail = {"loc": ["body", "messages"], "msg": "Field required"}
            return self.send(422, {"detail": [{**detail, "type": "missing"}]})
        if last == "odd error":
            return self.send(400, "not the usual shape")
        wants_tool = body.get("tools") and messages[-1]["role"] != "tool"
        base = {"id": "chatcmpl-1", "created": 1, "model": body["model"]}
        name = body["tools"][0]["function"]["name"] if wants_tool else None

        if not body.get("stream"):
            message = {"role": "assistant", "content": "Hello from NodeHelix"}
            if wants_tool:
                function = {"name": name, "arguments": '{"city": "Jakarta"}'}
                message["content"] = None
                message["tool_calls"] = [
                    {"id": "call_1", "type": "function", "function": function}
                ]
            choice = {
                "index": 0,
                "message": message,
                "finish_reason": "tool_calls" if wants_tool else "stop",
            }
            return self.send(
                200,
                {**base, "object": "chat.completion", "choices": [choice], "usage": USAGE},
            )

        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.end_headers()

        def event(data):
            self.wfile.write(f"data: {json.dumps(data)}\n\n".encode())

        def delta(delta, finish_reason=None):
            choice = {"index": 0, "delta": delta, "finish_reason": finish_reason}
            event({**base, "object": "chat.completion.chunk", "choices": [choice]})

        self.wfile.write(b": keep-alive\n\n")
        if last == "stream error":
            return event({"error": {"message": "The model is not available right now"}})
        if wants_tool:
            for call_id, function in [
                ("call_1", {"name": name, "arguments": ""}),
                (None, {"arguments": '{"city": '}),
                (None, {"arguments": '"Jakarta"}'}),
            ]:
                call = {"index": 0, "type": "function", "function": function}
                delta({"tool_calls": [{**call, "id": call_id} if call_id else call]})
            delta({}, "tool_calls")
        else:
            for word in ["Hello", " from", " NodeHelix"]:
                delta({"content": word})
            delta({}, "stop")
        event({**base, "object": "chat.completion.chunk", "choices": [], "usage": USAGE})
        self.wfile.write(b"data: [DONE]\n\n")


def start():
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.requests = []
    server.models = list(MODELS)
    server.url = f"http://127.0.0.1:{server.server_port}/api/v1"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
