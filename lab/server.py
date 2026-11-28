"""
Lab server: runs the three local sites the experiment needs.

  Target page     http://127.0.0.1:5000/   synthetic "account" data the extension tries to read
  Off-target page http://localhost:5002/   a DIFFERENT origin with its own fake data, used to
                                           tell "specific-site" apart from "broad" permissions
  Collector       http://127.0.0.1:5001/collect   stands in for an attacker's server; logs
                                           everything that reaches it

Why two hostnames? Chrome match patterns ignore the port, so "http://127.0.0.1/*" covers
127.0.0.1 on every port. Using "localhost" for the off-target page makes it a separate
host that a narrowly scoped extension should NOT be able to touch.

Run:  .venv\\Scripts\\python lab\\server.py
"""
import json
import threading
import time
from pathlib import Path

from flask import Flask, render_template, request

ROOT = Path(__file__).resolve().parent.parent
LOG_FILE = ROOT / "data" / "collector_log.jsonl"
LOG_FILE.parent.mkdir(exist_ok=True)

TEMPLATES = Path(__file__).parent / "templates"

# ---------------------------------------------------------------- target site (:5000)
target = Flask("target", template_folder=TEMPLATES)

TARGET_DATA = {
    "username": "research_user",
    "account_id": "CYBER-12345",
    "favorite_color": "Blue",
    "email": "fake@example.test",
}


@target.route("/")
def target_page():
    return render_template("target.html", data=TARGET_DATA)


# ---------------------------------------------------------------- off-target site (:5002)
offtarget = Flask("offtarget", template_folder=TEMPLATES)

OFFTARGET_DATA = {
    "username": "other_site_user",
    "account_id": "OFFSITE-99999",
    "favorite_color": "Green",
    "email": "other@example.test",
}


@offtarget.route("/")
def offtarget_page():
    return render_template("target.html", data=OFFTARGET_DATA, offtarget=True)


# ---------------------------------------------------------------- collector (:5001)
collector = Flask("collector")
_log_lock = threading.Lock()


@collector.route("/collect", methods=["GET", "POST", "OPTIONS"])
def collect():
    # Deliberately NO CORS headers. A content script's fetch() follows the page's
    # CORS rules, so the browser will refuse to hand the *response* back to the
    # script -- but a simple POST is still *sent* and still lands here. That gap
    # (can send, can't read reply) is one of the things the experiment shows.
    body = request.get_data(as_text=True)
    entry = {
        "ts": time.time(),
        "method": request.method,
        "path": request.full_path,
        "origin": request.headers.get("Origin"),
        "referer": request.headers.get("Referer"),
        "user_agent": request.headers.get("User-Agent"),
        "content_type": request.headers.get("Content-Type"),
        "body": body,
        "body_bytes": len(body.encode()),
    }
    with _log_lock, LOG_FILE.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")
    print(f"[collector] {request.method} origin={entry['origin']} body={body[:120]!r}")
    return "ok"


@collector.route("/log")
def show_log():
    """Quick view of what has been collected so far."""
    if not LOG_FILE.exists():
        return {"entries": []}
    lines = LOG_FILE.read_text(encoding="utf-8").splitlines()
    return {"entries": [json.loads(l) for l in lines]}


@collector.route("/reset", methods=["POST"])
def reset_log():
    """Clear the log between experimental runs."""
    with _log_lock:
        LOG_FILE.write_text("", encoding="utf-8")
    return "cleared"


def run(app, host, port):
    app.run(host=host, port=port, debug=False, use_reloader=False, threaded=True)


if __name__ == "__main__":
    threads = [
        threading.Thread(target=run, args=(target, "127.0.0.1", 5000), daemon=True),
        threading.Thread(target=run, args=(collector, "127.0.0.1", 5001), daemon=True),
        threading.Thread(target=run, args=(offtarget, "localhost", 5002), daemon=True),
    ]
    for t in threads:
        t.start()
    print("target    http://127.0.0.1:5000/")
    print("collector http://127.0.0.1:5001/collect   (view: /log)")
    print("offtarget http://localhost:5002/")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass
