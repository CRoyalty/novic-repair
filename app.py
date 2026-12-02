"""Run python3 app.py, then use the beginner screen in your regular browser."""

import argparse
import json
import os
import secrets
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from model_adapter import PROVIDERS, configured_key, generate
from workflow import (
    COMPARISONS, ROOT, UserInputError, demo_response, evaluate, load_tasks,
    make_messages, parse_response, readable_prompt, task_from_input,
)


def model_config(body, state):
    provider = body.get("provider", "openai")
    if provider not in PROVIDERS:
        raise UserInputError("Choose a supported model provider.")
    model = body.get("model") or state["models"].get(provider) or os.environ.get(provider.upper() + "_MODEL", "")
    return provider, model


def repair_action(body, state):
    task = task_from_input(body)
    condition = body.get("condition", "context_preserve")
    if condition.startswith("context_") and not task["specification"]:
        raise UserInputError("Describe what your code should do. This helps the model understand your intention.")
    messages = make_messages(task, condition)
    mode = body.get("mode", "live")
    metadata = {}
    if mode == "demo":
        response = demo_response(task)
        source = "authored_example_demo"
    elif mode == "manual":
        raw = body.get("response_json")
        if raw:
            response = parse_response(raw)
        else:
            response = parse_response({
                "faulty_line": None,
                "diagnosis": body.get("diagnosis", ""),
                "repaired_code": body.get("repaired_code", ""),
                "explanation": body.get("explanation", ""),
            })
        source = "manual_model_answer_unverified"
        metadata = {"reported_provider": body.get("provider"), "reported_model": body.get("model")}
    elif mode == "live":
        provider, model = model_config(body, state)
        raw, metadata = generate(provider, model, messages, state["keys"])
        try:
            response = parse_response(raw)
        except (ValueError, TypeError) as exc:
            return {"error": "The model answer did not match the requested format. Its raw text is below; you can copy it into Bring back an answer.",
                    "raw_output": raw, "model_metadata": metadata, "format_error": str(exc)}
        source = "live_llm"
    else:
        raise UserInputError("Unknown repair mode.")
    record = evaluate(task, response, source, condition if source != "authored_example_demo" else None, metadata)
    record["messages"] = messages
    return record


def comparison_action(body, state):
    task = task_from_input(body)
    if not task["specification"]:
        raise UserInputError("Add the intended behavior before comparing context conditions.")
    comparison = body.get("comparison", "context")
    if comparison not in COMPARISONS:
        raise UserInputError("Unknown comparison.")
    conditions = COMPARISONS[comparison]
    provider, model = model_config(body, state)
    result = {"comparison": comparison, "provider": provider, "model": model, "conditions": []}
    for condition in conditions:
        messages = make_messages(task, condition)
        entry = {"condition": condition, "prompt": readable_prompt(messages)}
        if body.get("run_live"):
            try:
                entry["record"] = repair_action({**body, "condition": condition, "mode": "live"}, state)
            except Exception as exc:
                entry["error"] = str(exc)
        result["conditions"].append(entry)
    return result


class WorkbenchServer(ThreadingHTTPServer):
    def __init__(self, address):
        super().__init__(address, Handler)
        self.state = {"keys": {}, "models": {}, "token": secrets.token_urlsafe(24)}


class Handler(BaseHTTPRequestHandler):
    def send(self, value, status=200, content_type="application/json; charset=utf-8"):
        data = value if isinstance(value, bytes) else json.dumps(value).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        assets = {"/": ("index.html", "text/html; charset=utf-8"),
              "/styles.css": ("styles.css", "text/css; charset=utf-8"),
              "/app.js": ("app.js", "text/javascript; charset=utf-8"),
              "/background.jpg": ("background.jpg", "image/jpeg")}

        if self.path in assets:
            name, mime = assets[self.path]
            return self.send((ROOT / "web" / name).read_bytes(), content_type=mime)
        if self.path == "/api/bootstrap":
            tasks = [{name: task[name] for name in ["id", "title", "category", "buggy_code", "specification", "visible_tests"]}
                     for task in load_tasks()]
            providers = {name: {**info, "configured": bool(configured_key(name, self.server.state["keys"])),
                                "model": self.server.state["models"].get(name) or os.environ.get(name.upper() + "_MODEL", "")}
                         for name, info in PROVIDERS.items()}
            return self.send({"tasks": tasks, "providers": providers, "token": self.server.state["token"]})
        self.send({"error": "Page not found."}, 404)

    def do_POST(self):
        # A local capability header also avoids blindly trusting a preview's Origin.
        allowed_hosts = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
        if self.headers.get("Host") not in allowed_hosts or not secrets.compare_digest(
                self.headers.get("X-Workbench-Token", ""), self.server.state["token"]):
            return self.send({"error": "Open the app directly at http://127.0.0.1:8765 and refresh it."}, 403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 60000:
                raise UserInputError("This request is too large.")
            body = json.loads(self.rfile.read(size))
            if not isinstance(body, dict):
                raise UserInputError("Send an input object.")
            if self.path == "/api/repair":
                value = repair_action(body, self.server.state)
            elif self.path == "/api/prompt":
                task = task_from_input(body)
                messages = make_messages(task, body.get("condition", "context_preserve"))
                value = {"prompt": readable_prompt(messages)}
            elif self.path == "/api/compare":
                value = comparison_action(body, self.server.state)
            elif self.path == "/api/configure":
                provider = body.get("provider")
                if provider not in PROVIDERS:
                    raise UserInputError("Choose a supported provider.")
                model = body.get("model", "").strip()
                if not model:
                    raise UserInputError("Enter an exact model ID.")
                if body.get("api_key"):
                    self.server.state["keys"][provider] = body["api_key"]
                if not configured_key(provider, self.server.state["keys"]):
                    raise UserInputError("Enter an API key. It will stay in this server session only.")
                self.server.state["models"][provider] = model
                value = {"configured": True, "provider": provider, "model": model,
                         "message": "Settings saved for this session. The first repair will verify provider access."}
            else:
                return self.send({"error": "Endpoint not found."}, 404)
            self.send(value)
        except Exception as exc:
            self.send({"error": str(exc)}, 400)

    def log_message(self, *args):
        # Never log API keys or pasted code to the terminal.
        pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    try:
        server = WorkbenchServer(("127.0.0.1", args.port))
    except OSError:
        raise SystemExit("This port is already in use. Stop the old app with Ctrl+C, or use --port 8766.")
    url = f"http://127.0.0.1:{args.port}"
    print(f"Novice Repair is running at {url}\nKeep this terminal open. Press Ctrl+C to stop.", flush=True)
    if not args.no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()
