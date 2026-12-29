# SPDX-License-Identifier: GPL-3.0-or-later
"""Launch a disposable Blender demo. Does not install the add-on or edit the examples."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from verify import BLENDER, DEMO, ROOT, isolated_env


def main():
    if not Path(BLENDER).is_file():
        raise SystemExit("Set BLENDER to the full path of your Blender executable.")
    with tempfile.TemporaryDirectory(prefix="fence-demo-") as tmp:
        for path in DEMO:
            shutil.copyfile(path, Path(tmp, path.name))
        flags = ["-b"] if "--background" in sys.argv[1:] else []
        print("Opening a disposable demo. Changes to these copies disappear on exit.", flush=True)
        result = subprocess.run(
            [BLENDER, *flags, "--factory-startup", "--disable-autoexec", "--python-exit-code", "1",
             "-P", str(ROOT / "tools" / "preview_scene.py"), "--", str(Path(tmp).resolve())],
            cwd=tmp, env=isolated_env(Path(tmp).resolve()))
        return result.returncode


if __name__ == "__main__":
    sys.exit(main())
