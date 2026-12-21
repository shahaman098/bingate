"""BinGate local browser UI server (Python standard library only, no network).

Usage:
    python3 server.py [--port 8000] [--host 127.0.0.1] [--pack demo_municipality.json]

Serves the static UI in web/ and JSON endpoints:
    GET  /api/config   -> default pack and available rule packs
    POST /api/state    -> full state for {pack, budget, min_sample, gate_on, answers}
    GET  /api/state    -> same via query string (for quick curl checks)

A missing or malformed rule pack returns ok=false with a readable error and
no bin advice (fail closed).
"""
from __future__ import annotations

import argparse
import errno
import json
import mimetypes
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Dict

from bingate.engine import CatalogError, ClassifierError, ROOT, RULE_DIR, build_state
from bingate.freetext import FreeTextError, try_item
from bingate.rules import RulePackError, list_rule_packs

WEB_DIR = ROOT / "web"
DEFAULT_PACK = "demo_municipality.json"
SERVER_CONFIG: Dict[str, Any] = {"default_pack": DEFAULT_PACK}


def error_payload(message: str, status: int = 422, kind: str = "rule_pack") -> Dict[str, Any]:
    return {"ok": False, "error": message, "error_kind": kind, "no_advice": True, "status": status}


def parse_bool(value: Any, default: bool = True) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    s = str(value).strip().lower()
    if s in ("1", "true", "yes", "on"):
        return True
    if s in ("0", "false", "no", "off"):
        return False
    raise ValueError("gate_on must be true or false")


def parse_answers(raw: Any) -> Dict[str, str]:
    if raw is None or raw == "":
        return {}
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            raise ValueError("answers must be a JSON object")
    if not isinstance(raw, dict):
        raise ValueError("answers must be an object of item_id -> option_id")
    return {str(k): str(v) for k, v in raw.items() if v}


def state_from_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    pack = payload.get("pack") or SERVER_CONFIG["default_pack"]
    budget = payload.get("budget", 0.25)
    min_sample = payload.get("min_sample", 15)
    gate_on = parse_bool(payload.get("gate_on"), True)
    answers = parse_answers(payload.get("answers"))
    return build_state(
        pack_file=pack,
        budget=budget,
        min_sample=min_sample,
        gate_on=gate_on,
        answers=answers,
        rule_dir=RULE_DIR,
        write_calibration_artifact=True,
    )


def state_response(payload: Dict[str, Any]) -> tuple[int, Dict[str, Any]]:
    """Fail-closed response builder shared by the HTTP handler and tests."""
    try:
        return 200, state_from_payload(payload)
    except RulePackError as exc:
        return 422, error_payload(str(exc), 422, "rule_pack")
    except ClassifierError as exc:
        return 422, error_payload(str(exc), 422, "classifier")
    except CatalogError as exc:
        return 422, error_payload(str(exc), 422, "catalog")
    except (ValueError, TypeError) as exc:
        return 400, error_payload(str(exc), 400, "request")
    except Exception as exc:  # fail closed on unexpected errors too
        return 500, error_payload(f"unexpected error: {exc}", 500, "internal")


def try_response(payload: Dict[str, Any]) -> tuple[int, Dict[str, Any]]:
    """Score a typed item with the current gate. Fails closed like state_response."""
    try:
        return 200, try_item(
            payload.get("text"),
            pack_file=payload.get("pack") or SERVER_CONFIG["default_pack"],
            budget=payload.get("budget", 0.25),
            min_sample=payload.get("min_sample", 15),
            answer=payload.get("answer") or None,
        )
    except FreeTextError as exc:
        return 400, error_payload(str(exc), 400, "request")
    except RulePackError as exc:
        return 422, error_payload(str(exc), 422, "rule_pack")
    except ClassifierError as exc:
        return 422, error_payload(str(exc), 422, "classifier")
    except CatalogError as exc:
        return 422, error_payload(str(exc), 422, "catalog")
    except (ValueError, TypeError) as exc:
        return 400, error_payload(str(exc), 400, "request")
    except Exception as exc:  # fail closed on unexpected errors too
        return 500, error_payload(f"unexpected error: {exc}", 500, "internal")


class BinGateHandler(BaseHTTPRequestHandler):
    server_version = "BinGateLocal/1.0"

    def log_message(self, fmt: str, *args: Any) -> None:  # quieter console
        if "/api/" in (args[0] if args else ""):
            return
        super().log_message(fmt, *args)

    def _send_json(self, status: int, payload: Any) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, path: Path) -> None:
        if not path.exists() or not path.is_file():
            self._send_json(404, {"ok": False, "error": "not found"})
            return
        data = path.read_bytes()
        ctype = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        if path.suffix == ".js":
            ctype = "application/javascript; charset=utf-8"
        elif path.suffix == ".css":
            ctype = "text/css; charset=utf-8"
        elif path.suffix == ".html":
            ctype = "text/html; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _handle_state(self, payload: Dict[str, Any]) -> None:
        status, body = state_response(payload)
        self._send_json(status, body)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        if path in ("/", "/index.html"):
            self._send_file(WEB_DIR / "index.html")
            return
        if path.startswith("/static/"):
            rel = path[len("/static/"):]
            target = (WEB_DIR / rel).resolve()
            try:
                target.relative_to(WEB_DIR.resolve())
            except ValueError:
                self._send_json(403, {"ok": False, "error": "forbidden"})
                return
            self._send_file(target)
            return
        if path == "/api/config":
            cfg = dict(SERVER_CONFIG)
            cfg["rule_packs"] = list_rule_packs(RULE_DIR)
            self._send_json(200, cfg)
            return
        if path == "/api/state":
            qs = urllib.parse.parse_qs(parsed.query)
            payload: Dict[str, Any] = {}
            for key in ("pack", "budget", "min_sample", "gate_on", "answers"):
                if key in qs and qs[key]:
                    payload[key] = qs[key][0]
            self._handle_state(payload)
            return
        if path == "/api/try":
            qs = urllib.parse.parse_qs(parsed.query)
            payload = {k: qs[k][0] for k in ("text", "pack", "budget", "min_sample", "answer") if qs.get(k)}
            status, body = try_response(payload)
            self._send_json(status, body)
            return
        if path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        self._send_json(404, {"ok": False, "error": "not found"})

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path not in ("/api/state", "/api/try"):
            self._send_json(404, {"ok": False, "error": "not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length > 1_000_000:
            self._send_json(413, error_payload("request body too large", 413, "request"))
            return
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("request body must be a JSON object")
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
            self._send_json(400, error_payload(f"invalid JSON request: {exc}", 400, "request"))
            return
        if parsed.path == "/api/try":
            status, body = try_response(payload)
            self._send_json(status, body)
            return
        self._handle_state(payload)


def create_server(host: str = "127.0.0.1", port: int = 8000, default_pack: str = DEFAULT_PACK) -> ThreadingHTTPServer:
    SERVER_CONFIG["default_pack"] = default_pack
    return ThreadingHTTPServer((host, port), BinGateHandler)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the BinGate local UI server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--pack", default=DEFAULT_PACK, help="default rule pack file (name in rule_packs/ or path)")
    args = parser.parse_args()
    SERVER_CONFIG["default_pack"] = args.pack
    if args.port is not None:
        httpd = create_server(args.host, args.port, args.pack)
    else:
        try:
            httpd = create_server(args.host, 8000, args.pack)
        except OSError as exc:
            if exc.errno != errno.EADDRINUSE:
                raise
            httpd = create_server(args.host, 0, args.pack)
    addr, port = httpd.server_address[:2]
    print(f"BinGate UI running at http://{addr}:{port}")
    print(f"Default rule pack: {args.pack}")
    print("Open the address in a browser. Press Ctrl+C to stop.")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
