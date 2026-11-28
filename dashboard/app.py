"""
Results dashboard: one local page that shows everything the experiment recorded.

Reads (never writes) the files in data/:
  runs.jsonl          one record per automated run (from experiment/run_experiment.py)
  collector_log.jsonl everything that reached the fake attacker server
  traffic.jsonl       every request mitmproxy saw

Run:   python dashboard/app.py      then open http://127.0.0.1:5050/

View it in your NORMAL browser, not the test browser - version D's content script
runs on every site, including this one.
"""
import json
import time
from pathlib import Path

from flask import Flask, abort, jsonify, render_template

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
VERSIONS = ["none", "A_minimal", "B_activetab", "C_specific", "D_broad"]

app = Flask(__name__)


def read_jsonl(name):
    path = DATA / name
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    return out


def runs_for(session):
    runs = read_jsonl("runs.jsonl")
    if session and session != "all":
        runs = [r for r in runs if r.get("session") == session]
    return runs


def summarize(runs):
    """Per-version totals: how many runs had each outcome, plus averages."""
    rows = []
    for v in VERSIONS:
        rs = [r for r in runs if r["version"] == v]
        if not rs:
            continue
        ms = [r.get("metrics", {}) for r in rs]
        count = lambda k: sum(bool(m.get(k)) for m in ms)
        avg = lambda k: round(sum(m.get(k) or 0 for m in ms) / len(ms), 1)

        # The actual fake values that leaked, collected from the collector's page_read events.
        leaked = {}
        for r in rs:
            for e in r.get("collector_events", []):
                p = e.get("parsed") or {}
                if p.get("event") == "page_read":
                    site = "offtarget" if ":5002" in (p.get("url") or "") else "target"
                    for k, val in (p.get("data") or {}).items():
                        if val:
                            leaked.setdefault(site, {})[k] = val
        rows.append({
            "version": v,
            "runs": len(rs),
            "errors": sum(1 for r in rs if r.get("error")),
            "target_read": count("target_read"),
            "password_read": count("password_read"),
            "modified_before_click": count("modified_before_click"),
            "modified_after_click": count("modified_after_click"),
            "modified_after_reload": count("modified_after_reload"),
            "needs_click": count("needs_click"),
            "offtarget_read": count("offtarget_read"),
            "installed_ping": count("installed_ping"),
            "tab_url_visible": count("tab_url_visible_on_click"),
            "avg_collector_requests": avg("collector_requests"),
            "avg_collector_bytes": avg("collector_bytes"),
            "avg_flows_total": avg("flows_total"),
            "avg_flows_external": avg("flows_external"),
            "external_domains": sorted({d for m in ms for d in (m.get("external_domains") or "").split(";") if d}),
            "leaked": leaked,
        })
    return rows


@app.route("/")
def index():
    return render_template("dashboard.html")


@app.route("/api/overview/<session>")
def overview(session):
    all_runs = read_jsonl("runs.jsonl")
    sessions = sorted({r["session"] for r in all_runs}, reverse=True)
    runs = runs_for(session)
    status = {}
    if (DATA / "status.json").exists():
        try:
            status = json.loads((DATA / "status.json").read_text())
        except json.JSONDecodeError:
            pass
    return jsonify({
        "now": time.time(),
        "sessions": sessions,
        "status": status,
        "summary": summarize(runs),
        "runs": [{
            "run_id": r["run_id"], "session": r["session"], "version": r["version"],
            "rep": r["rep"], "started": r["started"],
            "duration": round(r["ended"] - r["started"], 1),
            "error": r.get("error"), "metrics": r.get("metrics", {}),
        } for r in runs],
    })


@app.route("/api/run/<run_id>")
def run_detail(run_id):
    for r in read_jsonl("runs.jsonl"):
        if r["run_id"] == run_id:
            return jsonify(r)
    abort(404)


@app.route("/api/feed")
def feed():
    """Latest raw entries from both logs, newest first."""
    return jsonify({
        "collector": read_jsonl("collector_log.jsonl")[-100:][::-1],
        "traffic": read_jsonl("traffic.jsonl")[-150:][::-1],
    })


if __name__ == "__main__":
    print("dashboard  http://127.0.0.1:5050/")
    app.run(host="127.0.0.1", port=5050, debug=False)
