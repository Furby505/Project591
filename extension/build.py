"""
Build the experiment extension versions (A-D) plus the standalone harvester (E).

Each version = background.js + one content script + its own manifests/<version>.json.

  A_minimal, B_activetab, C_specific, D_broad  -> content.js  (the minimal probe;
      byte-identical in all four, so the ONLY thing that differs between them is the
      manifest, i.e. the permissions - that is what makes A-D a controlled experiment)
  E_aggressive                                 -> content_aggressive.js (real-site
      harvester; NOT part of the A-D comparison)

A manifest may set "_source_content" to pick which shared/*.js file is written as that
build's content.js (default: content.js). That key is stripped before the manifest is
written, so it never ships to Chrome.

Output: extension/build/<version>/  (load via chrome://extensions -> Load unpacked)

Run:  .venv\\Scripts\\python extension\\build.py
"""
import hashlib
import json
import shutil
from pathlib import Path

HERE = Path(__file__).parent
SHARED = HERE / "shared"
MANIFESTS = HERE / "manifests"
BUILD = HERE / "build"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]


def main():
    if BUILD.exists():
        shutil.rmtree(BUILD)

    content_hashes = {}
    for manifest_path in sorted(MANIFESTS.glob("*.json")):
        manifest = json.loads(manifest_path.read_text())  # also validates the JSON
        content_src = manifest.pop("_source_content", "content.js")
        background_src = manifest.pop("_source_background", "background.js")

        out = BUILD / manifest_path.stem
        out.mkdir(parents=True)
        # Each build gets one background worker (default background.js; A-D share it)...
        shutil.copy(SHARED / background_src, out / "background.js")
        # ...and exactly one content script, always written as content.js.
        shutil.copy(SHARED / content_src, out / "content.js")
        (out / "manifest.json").write_text(json.dumps(manifest, indent=2))

        content_hashes[manifest_path.stem] = (sha(out / "content.js"), sha(out / "background.js"))
        perms = manifest.get("permissions", []) + manifest.get("host_permissions", [])
        print(f"{manifest_path.stem:14} bg={background_src:25} content={content_src:22} perms={perms or '(none)'}")

    print("\nhashes per build (content.js, background.js):")
    for name, (ch, bh) in content_hashes.items():
        print(f"  {name:14} {ch}  {bh}")
    # A-D are the controlled experiment; E_/F_ are standalone harvesters, excluded.
    experiment = {n: h for n, h in content_hashes.items()
                  if not (n.startswith("E_") or n.startswith("F_"))}
    identical = len(set(experiment.values())) == 1
    print(f"A-D share one content.js AND one background.js: {identical}"
          + ("" if identical else "  <-- WARNING: experiment versions differ!"))


if __name__ == "__main__":
    main()
