# SPDX-License-Identifier: GPL-3.0-or-later
"""Build, validate and exercise the packaged extension in a throwaway profile."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import sys

ROOT = Path(__file__).resolve().parent
BLENDER = os.environ.get("BLENDER") or shutil.which("blender") or "/Applications/Blender.app/Contents/MacOS/Blender"
DEMO = [ROOT / "examples" / f"{side}.blend" for side in ("before","after")]


def file_hashes():
    return [hashlib.sha256(p.read_bytes()).hexdigest() for p in DEMO]


def isolated_env(tmp):
    env = os.environ.copy()
    for key in ("RESOURCES", "CONFIG", "SCRIPTS", "EXTENSIONS", "DATAFILES"):
        directory = Path(tmp) if key == "RESOURCES" else Path(tmp, key.lower())
        env["BLENDER_USER_" + key] = str(directory)
    return env


def verify():
    subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"],
                   cwd=ROOT, check=True)
    if not Path(BLENDER).is_file():
        raise SystemExit("Set BLENDER to your Blender executable, then run verify.py again.")
    with tempfile.TemporaryDirectory(prefix="edit-fence-") as tmp:
        env = isolated_env(tmp)

        def run(*args, expected=0):
            cmd = [BLENDER, "-t", "2", "-b", "--factory-startup", "--disable-autoexec",
                   "--python-exit-code", "1", *map(str, args)]
            completed = subprocess.run(cmd, cwd=ROOT, env=env)
            if completed.returncode != expected:
                raise SystemExit(f"Expected {expected}, received {completed.returncode} for {args}")

        run("-c","extension","build","--source-dir",ROOT/"edit_fence","--output-dir",tmp)
        package, = Path(tmp).glob("edit_fence-*.zip")
        run("-c","extension","validate",package)
        run("-c","extension","install-file","--repo","user_default","--no-prefs",package)
        run("-P", ROOT/"tests"/"blender_tests.py")
        initial = file_hashes()
        report = Path(tmp,"result.json")
        compare = ["-P",ROOT/"tools"/"compare.py","--"]
        run(*compare,*DEMO,"--allow","Mirror","--report",report,"--fail-on-review",expected=2)
        data = json.loads(report.read_text(encoding="utf-8"))
        issues = {item["name"]: item for item in data["objects"]}
        if not (set(issues) == {"Mirror", "Front wheel"} and data["review_count"] == 2
                and issues["Mirror"]["after"]["boundary"] == 4
                and issues["Front wheel"]["outside_scope"]
                and issues["Front wheel"]["delta_xyz"] == [-.32, -.42, .38]):
            raise SystemExit(f"Unexpected comparison: {data}")
        run(*compare,DEMO[0],DEMO[0],"--allow","Mirror","--fail-on-review")
        restricted = Path(tmp, "repaint.json")
        run(*compare, *DEMO, "--only", "materials", "--report", restricted,
            "--fail-on-review", expected=2)
        paint = json.loads(restricted.read_text(encoding="utf-8"))
        reasons = {item["name"]: item["review"] for item in paint["objects"]}
        if (paint.get("policy") != "materials" or paint["review_count"] != 2
                or "Unexpected: Geometry" not in reasons.get("Mirror", [])
                or "Unexpected: World transform" not in reasons.get("Front wheel", [])):
            raise SystemExit(f"Unexpected restricted comparison: {paint}")
        if file_hashes() != initial:
            raise SystemExit("An input file changed")
        (ROOT/"dist").mkdir(exist_ok=True)
        shutil.copyfile(package, ROOT/"dist"/package.name)
        print(f"PASS: extension, mesh tests, three CLI cases, unchanged input files. Built dist/{package.name}")


if __name__ == "__main__":
    verify()
