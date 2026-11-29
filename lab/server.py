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


def _read_entries():
    if not LOG_FILE.exists():
        return []
    lines = LOG_FILE.read_text(encoding="utf-8").splitlines()
    return [json.loads(l) for l in lines if l.strip()]


LOG_PAGE = """<!doctype html>
<html><head><meta charset="utf-8"><title>Collector log</title>
<style>
  body { font-family: system-ui, sans-serif; margin: 1.5rem; }
  .bar { display: flex; gap: 1rem; align-items: center; margin-bottom: 1rem; }
  button { font-size: 1rem; padding: .5rem 1rem; cursor: pointer; }
  #clear { background: #c62828; color: #fff; border: 0; border-radius: 4px; }
  pre { background: #f5f5f5; padding: 1rem; border-radius: 4px; white-space: pre-wrap;
        word-break: break-word; font-size: .85rem; }
</style></head>
<body>
  <div class="bar">
    <strong id="count"></strong>
    <button id="clear">Clear collector log</button>
    <button onclick="location.reload()">Refresh</button>
    <span id="msg"></span>
  </div>
  <pre id="log"></pre>
<script>
  const entries = __ENTRIES__;
  document.getElementById("count").textContent = entries.length + " entries";
  document.getElementById("log").textContent = JSON.stringify({ entries }, null, 2);
  document.getElementById("clear").onclick = async () => {
    if (!confirm("Clear the collector log? (A backup copy is saved in data/collector_archive/)")) return;
    const r = await fetch("/reset", { method: "POST" });
    document.getElementById("msg").textContent = await r.text();
    location.reload();
  };
</script>
</body></html>"""


@collector.route("/log")
def show_log():
    """Readable view of what has been collected so far, with a Clear button."""
    # json.dumps output is safe inside <script> once "</" is escaped.
    payload = json.dumps(_read_entries()).replace("</", "<\\/")
    return LOG_PAGE.replace("__ENTRIES__", payload)


@collector.route("/log.json")
def show_log_json():
    """Raw log as JSON, for scripts."""
    return {"entries": _read_entries()}


@collector.route("/reset", methods=["POST"])
def reset_log():
    """Clear the log between experimental runs. The old contents are archived, not lost."""
    with _log_lock:
        if LOG_FILE.exists() and LOG_FILE.stat().st_size > 0:
            archive = LOG_FILE.parent / "collector_archive"
            archive.mkdir(exist_ok=True)
            stamp = time.strftime("%Y%m%d_%H%M%S")
            (archive / f"collector_log_{stamp}.jsonl").write_bytes(LOG_FILE.read_bytes())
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
