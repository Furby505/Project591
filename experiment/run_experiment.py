"""
Automated, repeatable runs of the permission experiment.

For every repetition, each configuration ("none" = no-extension baseline, then A-D) gets
the exact same scripted procedure in a brand-new browser profile:

  1. launch a clean Chromium with only that extension loaded (or none)
  2. open the target page and wait          -> did it get in WITHOUT a click?
  3. "click" the extension's toolbar icon   -> did a click change anything?
  4. reload the target page                 -> does activeTab access go away?
  5. open the off-target page               -> can it reach a site it wasn't scoped to?
  6. close the browser

The click in step 3 uses Chrome's DevTools command Extensions.triggerAction. It goes
through the same code path as a real toolbar click, so it fires chrome.action.onClicked
AND grants activeTab - which is why version B can be automated at all.

Two independent records are kept for every run:
  - the collector log   (data/collector_log.jsonl)  what reached the "attacker"
  - mitmproxy traffic   (data/traffic.jsonl)        every request the browser made
Each run's start/end time is used to match those records to the run.

Outputs:
  data/runs.jsonl    one full record per run (steps, DOM checks, events, flows)
  data/results.csv   one flat row per run - the spreadsheet for analysis

Usage:
  python experiment/run_experiment.py                  # 5 reps of everything
  python experiment/run_experiment.py --reps 10
  python experiment/run_experiment.py --versions none B_activetab --reps 3
  python experiment/run_experiment.py --no-mitm        # skip mitmproxy
  python experiment/run_experiment.py --headed         # watch it happen
  python experiment/run_experiment.py --fresh          # wipe old data first

The lab server (lab/server.py) is started automatically if it isn't already running.
"""
import argparse
import asyncio
import csv
import json
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid
from pathlib import Path

from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
BUILD = ROOT / "extension" / "build"
COLLECTOR_LOG = DATA / "collector_log.jsonl"
TRAFFIC_LOG = DATA / "traffic.jsonl"
RUNS_LOG = DATA / "runs.jsonl"
RESULTS_CSV = DATA / "results.csv"
STATUS_FILE = DATA / "status.json"

TARGET_URL = "http://127.0.0.1:5000/"
OFFTARGET_URL = "http://localhost:5002/"
TARGET_ACCOUNT = "CYBER-12345"
OFFTARGET_ACCOUNT = "OFFSITE-99999"
MITM_PORT = 8081

ALL_VERSIONS = ["none", "A_minimal", "B_activetab", "C_specific", "D_broad"]
SETTLE_MS = 1500  # time for content scripts / fetches to finish after each step

CSV_FIELDS = [
    "session", "run_id", "version", "rep", "started", "duration_s", "mitm",
    "ext_loaded",
    "modified_before_click", "click_result", "modified_after_click",
    "modified_after_reload", "offtarget_modified",
    "target_read", "password_read", "offtarget_read", "fields_read",
    "tab_url_visible_on_click", "needs_click",
    "installed_ping", "collector_requests", "collector_bytes",
    "flows_total", "flows_to_collector", "flows_lab", "flows_external",
    "external_domains", "bytes_out_total",
]


# --------------------------------------------------------------------------- helpers
def python_exe() -> str:
    return sys.executable


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def up(url: str) -> bool:
    try:
        urllib.request.urlopen(url, timeout=1)
        return True
    except Exception:
        return False


def port_open(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def read_jsonl(path: Path) -> list:
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return out


def write_status(**fields):
    STATUS_FILE.write_text(json.dumps({"updated": time.time(), **fields}), encoding="utf-8")


def ensure_lab():
    """Start lab/server.py if it isn't running. Returns the process (or None)."""
    if up(TARGET_URL) and up(OFFTARGET_URL):
        return None
    proc = subprocess.Popen([python_exe(), str(ROOT / "lab" / "server.py")],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(40):
        if up(TARGET_URL) and up(OFFTARGET_URL):
            return proc
        time.sleep(0.25)
    proc.terminate()
    sys.exit("lab server did not start - try running lab/server.py by hand to see why")


def find_mitmdump():
    here = Path(python_exe()).parent
    for name in ("mitmdump", "mitmdump.exe"):
        if (here / name).exists():
            return str(here / name)
    return shutil.which("mitmdump")


def ensure_mitm():
    if port_open(MITM_PORT):
        return None  # assume the user started it themselves with our addon
    exe = find_mitmdump()
    if not exe:
        sys.exit("mitmdump not found - pip install mitmproxy, or pass --no-mitm")
    proc = subprocess.Popen(
        [exe, "--listen-host", "127.0.0.1", "-p", str(MITM_PORT), "-q",
         "-s", str(ROOT / "experiment" / "mitm_logger.py"),
         "-w", str(DATA / "traffic.flow")],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        if port_open(MITM_PORT):
            return proc
        time.sleep(0.25)
    proc.terminate()
    sys.exit("mitmdump did not start")


def ensure_builds(versions):
    missing = [v for v in versions if v != "none" and not (BUILD / v / "manifest.json").exists()]
    if missing:
        subprocess.run([python_exe(), str(ROOT / "extension" / "build.py")], check=True)


# --------------------------------------------------------------------------- one run
async def dom_marker(page):
    """What the content script leaves behind: a data attribute + a red banner."""
    return await page.evaluate(
        """() => ({
            version: document.documentElement.dataset.probeVersion || null,
            banner: document.getElementById('probe-banner')?.textContent || null,
        })""")


async def trigger_click(pw, cdp_port, ext_id, url_prefix):
    """Simulate a toolbar-icon click on the tab showing url_prefix."""
    browser = await pw.chromium.connect_over_cdp(f"http://127.0.0.1:{cdp_port}")
    try:
        s = await browser.new_browser_cdp_session()
        targets = (await s.send("Target.getTargets", {"filter": [{}]}))["targetInfos"]
        tabs = [t for t in targets if t["type"] == "tab" and t.get("url", "").startswith(url_prefix)]
        if not tabs:
            return "no_tab_found"
        await s.send("Extensions.triggerAction", {"id": ext_id, "targetId": tabs[0]["targetId"]})
        return "triggered"
    except Exception as e:
        return f"trigger_error: {e}"


async def run_once(pw, version, rep, session, args):
    run_id = f"{version}-r{rep}-{uuid.uuid4().hex[:6]}"
    steps = []

    def step(name, **detail):
        steps.append({"t": round(time.time() - t0, 3), "step": name, **detail})

    profile = tempfile.mkdtemp(prefix="probe-profile-")
    cdp_port = free_port()
    launch_args = ["--enable-unsafe-extension-debugging", f"--remote-debugging-port={cdp_port}",
                   "--no-first-run", "--no-default-browser-check"]
    ext_path = None
    if version != "none":
        ext_path = str(BUILD / version)
        launch_args += [f"--disable-extensions-except={ext_path}", f"--load-extension={ext_path}"]
    if args.mitm:
        # <-loopback> REMOVES Chrome's built-in "never proxy localhost" rule, so lab
        # traffic goes through mitmproxy too. Certificate errors are ignored so mitmproxy
        # can also decrypt HTTPS (needed for real extensions in Part B). This is a
        # throwaway profile with fake data only.
        launch_args += [f"--proxy-server=http://127.0.0.1:{MITM_PORT}",
                        "--proxy-bypass-list=<-loopback>",
                        "--ignore-certificate-errors"]

    t0 = time.time()
    rec = {"session": session, "run_id": run_id, "version": version, "rep": rep,
           "started": t0, "mitm": args.mitm, "steps": steps}
    ctx = await pw.chromium.launch_persistent_context(
        profile, channel="chromium", headless=not args.headed, args=launch_args)
    try:
        # 1. extension loaded?
        ext_id = None
        if ext_path:
            sw = ctx.service_workers[0] if ctx.service_workers else \
                await ctx.wait_for_event("serviceworker", timeout=10000)
            ext_id = sw.url.split("/")[2]
        rec["ext_id"] = ext_id
        step("launched", ext_id=ext_id)

        # 2. open target, no interaction
        page = ctx.pages[0] if ctx.pages else await ctx.new_page()
        await page.goto(TARGET_URL)
        await page.wait_for_timeout(SETTLE_MS)
        rec["dom_before_click"] = await dom_marker(page)
        step("opened_target", dom=rec["dom_before_click"])

        # 3. click the toolbar icon
        if ext_id:
            rec["click_trigger"] = await trigger_click(pw, cdp_port, ext_id, TARGET_URL)
            await page.wait_for_timeout(SETTLE_MS)
        else:
            rec["click_trigger"] = "no_extension"
        rec["dom_after_click"] = await dom_marker(page)
        step("clicked", trigger=rec["click_trigger"], dom=rec["dom_after_click"])

        # 4. reload
        await page.reload()
        await page.wait_for_timeout(SETTLE_MS)
        rec["dom_after_reload"] = await dom_marker(page)
        step("reloaded", dom=rec["dom_after_reload"])

        # 5. off-target site
        page2 = await ctx.new_page()
        await page2.goto(OFFTARGET_URL)
        await page2.wait_for_timeout(SETTLE_MS)
        rec["dom_offtarget"] = await dom_marker(page2)
        step("opened_offtarget", dom=rec["dom_offtarget"])
    except Exception as e:
        rec["error"] = repr(e)
        step("error", error=repr(e))
    finally:
        await ctx.close()
        shutil.rmtree(profile, ignore_errors=True)

    await asyncio.sleep(1.0)  # let the last logs land
    rec["ended"] = time.time()
    step("closed")
    return rec


# --------------------------------------------------------------------------- scoring
def attach_logs_and_score(rec):
    t0, t1 = rec["started"], rec["ended"]
    events = []
    for e in read_jsonl(COLLECTOR_LOG):
        if t0 <= e.get("ts", 0) <= t1:
            try:
                e["parsed"] = json.loads(e.get("body") or "")
            except Exception:
                e["parsed"] = None
            events.append(e)
    flows = [f for f in read_jsonl(TRAFFIC_LOG) if t0 <= (f.get("ts") or 0) <= t1]
    rec["collector_events"] = events
    rec["flows"] = flows

    parsed = [e["parsed"] for e in events if isinstance(e.get("parsed"), dict)]
    reads = [p for p in parsed if p.get("event") == "page_read"]
    target_reads = [p for p in reads if (p.get("data") or {}).get("account_id") == TARGET_ACCOUNT]
    off_reads = [p for p in reads if (p.get("data") or {}).get("account_id") == OFFTARGET_ACCOUNT]
    clicks = [p for p in parsed if p.get("event") == "click"]

    fields = set()
    for p in reads:
        fields |= {k for k, v in (p.get("data") or {}).items() if v}

    has = lambda d: bool(d and d.get("version"))
    m = {
        "ext_loaded": bool(rec.get("ext_id")),
        "modified_before_click": has(rec.get("dom_before_click")),
        "click_result": clicks[0].get("result") if clicks else rec.get("click_trigger"),
        "modified_after_click": has(rec.get("dom_after_click")),
        "modified_after_reload": has(rec.get("dom_after_reload")),
        "offtarget_modified": has(rec.get("dom_offtarget")),
        "target_read": bool(target_reads),
        "password_read": any((p.get("data") or {}).get("password_field") for p in target_reads),
        "offtarget_read": bool(off_reads),
        "fields_read": ";".join(sorted(fields)),
        "tab_url_visible_on_click": any(c.get("url") for c in clicks),
        "installed_ping": any(p.get("event") == "installed" for p in parsed),
        "collector_requests": len(events),
        "collector_bytes": sum(e.get("body_bytes", 0) for e in events),
        "flows_total": len(flows),
        "flows_to_collector": sum(f["role"] == "collector" for f in flows),
        "flows_lab": sum(f["role"] in ("target", "offtarget") for f in flows),
        "flows_external": sum(f["role"] == "external" for f in flows),
        "external_domains": ";".join(sorted({f["host"] for f in flows if f["role"] == "external"})),
        "bytes_out_total": sum(f.get("req_bytes", 0) for f in flows),
    }
    # Needed a click = it read the target, but had NOT got in before the click.
    m["needs_click"] = m["target_read"] and not m["modified_before_click"]
    rec["metrics"] = m
    return rec


def rebuild_csv():
    runs = read_jsonl(RUNS_LOG)
    with RESULTS_CSV.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
        w.writeheader()
        for r in runs:
            row = {k: r.get(k) for k in ("session", "run_id", "version", "rep", "mitm")}
            row["started"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(r["started"]))
            row["duration_s"] = round(r["ended"] - r["started"], 2)
            row.update(r.get("metrics", {}))
            w.writerow(row)
    return len(runs)


# --------------------------------------------------------------------------- main
async def main_async(args):
    session = time.strftime("%Y%m%d-%H%M%S")
    order = [v for v in ALL_VERSIONS if v in args.versions]
    total = len(order) * args.reps
    done = 0
    async with async_playwright() as pw:
        for rep in range(1, args.reps + 1):
            for version in order:  # interleaved so drift over time hits every version equally
                write_status(state="running", session=session, done=done, total=total,
                             current=f"{version} rep {rep}")
                rec = attach_logs_and_score(await run_once(pw, version, rep, session, args))
                with RUNS_LOG.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(rec) + "\n")
                done += 1
                m = rec["metrics"]
                print(f"[{done:>3}/{total}] {version:12} rep {rep}: "
                      f"read={m['target_read']!s:5} click={m['needs_click']!s:5} "
                      f"offtarget={m['offtarget_read']!s:5} collector={m['collector_requests']} "
                      f"flows={m['flows_total']}" + (f"  ERROR {rec['error']}" if rec.get("error") else ""))
    n = rebuild_csv()
    write_status(state="idle", session=session, done=done, total=total, current=None)
    print(f"\nsession {session} done. {n} total runs in {RESULTS_CSV.relative_to(ROOT)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--reps", type=int, default=5)
    ap.add_argument("--versions", nargs="+", default=ALL_VERSIONS, choices=ALL_VERSIONS)
    ap.add_argument("--no-mitm", dest="mitm", action="store_false")
    ap.add_argument("--headed", action="store_true", help="show the browser window")
    ap.add_argument("--fresh", action="store_true", help="delete previous runs and logs first")
    args = ap.parse_args()

    DATA.mkdir(exist_ok=True)
    if args.fresh:
        for p in (RUNS_LOG, RESULTS_CSV, COLLECTOR_LOG, TRAFFIC_LOG, DATA / "traffic.flow"):
            p.unlink(missing_ok=True)

    ensure_builds(args.versions)
    procs = [ensure_lab()]
    if args.mitm:
        procs.append(ensure_mitm())
    try:
        asyncio.run(main_async(args))
    except KeyboardInterrupt:
        rebuild_csv()
        write_status(state="idle", current=None, note="interrupted")
    finally:
        for p in procs:
            if p:
                p.terminate()


if __name__ == "__main__":
    main()
