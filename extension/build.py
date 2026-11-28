"""
Build the four experimental extension versions.

Each version = the SAME shared/*.js + its own manifests/<version>.json.
Output: extension/build/<version>/  (load these via chrome://extensions -> Load unpacked)

Because every build copies the identical shared files, the only variable that can
differ between versions is the manifest - i.e. the permissions.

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
    for manifest_path in sorted(MANIFESTS.glob("*.json")):
        manifest = json.loads(manifest_path.read_text())  # also validates the JSON
        out = BUILD / manifest_path.stem
        out.mkdir(parents=True)
        for js in SHARED.glob("*.js"):
            shutil.copy(js, out / js.name)
        (out / "manifest.json").write_text(json.dumps(manifest, indent=2))
        perms = manifest.get("permissions", []) + manifest.get("host_permissions", [])
        print(f"{manifest_path.stem:14} perms={perms or '(none)'}")
    print("shared code hashes (identical in every build):",
          {p.name: sha(p) for p in SHARED.glob("*.js")})


if __name__ == "__main__":
    main()
