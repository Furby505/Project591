"""
mitmproxy addon: writes one JSON line per HTTP(S) request to data/traffic.jsonl.

This is the SECOND, independent record of network behavior. The collector only sees
requests that reach it; mitmproxy sees every request the test browser makes - to the
lab sites, to the collector, and to anywhere else (Chrome's own background traffic,
or a real extension's servers in Part B).

Started automatically by experiment/run_experiment.py. To run it by hand:
    mitmdump --listen-host 127.0.0.1 -p 8081 -s experiment/mitm_logger.py
"""
import json
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "traffic.jsonl"
OUT.parent.mkdir(exist_ok=True)

# Which lab component a (host, port) pair is. Everything else is "external".
LAB_ROLES = {
    ("127.0.0.1", 5000): "target",
    ("127.0.0.1", 5001): "collector",
    ("localhost", 5002): "offtarget",
    ("127.0.0.1", 5002): "offtarget",
}

_lock = threading.Lock()


def classify(host: str, port: int) -> str:
    return LAB_ROLES.get((host, port), "external")


class TrafficLogger:
    def response(self, flow):
        self._write(flow)

    def error(self, flow):
        # Failed requests (refused, TLS errors, ...) still count as attempted traffic.
        self._write(flow)

    def _write(self, flow):
        req = flow.request
        resp = flow.response
        host = req.pretty_host
        rec = {
            "ts": req.timestamp_start,
            "ts_end": resp.timestamp_end if resp and resp.timestamp_end else None,
            "method": req.method,
            "scheme": req.scheme,
            "host": host,
            "port": req.port,
            "path": req.path,
            "role": classify(host, req.port),
            "status": resp.status_code if resp else None,
            "error": str(flow.error) if flow.error else None,
            "req_bytes": len(req.raw_content or b""),
            "resp_bytes": len(resp.raw_content or b"") if resp else 0,
            "origin": req.headers.get("Origin"),
            "referer": req.headers.get("Referer"),
            "content_type": req.headers.get("Content-Type"),
            "user_agent": req.headers.get("User-Agent"),
        }
        with _lock, OUT.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")


addons = [TrafficLogger()]
