# SPDX-License-Identifier: GPL-3.0-or-later
"""Run with Blender in a fresh background process. See the root README."""
import argparse
import sys
from pathlib import Path
import bpy

if not bpy.app.background:
    raise RuntimeError("Run this script in a fresh background Blender process.")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from edit_fence import engine
from edit_fence.scan import snapshot


def read_file(path, allowed, frame, policy="any"):
    if path.suffix.lower() != ".blend" or not path.is_file():
        raise ValueError(f"Expected an existing .blend file: {path}")
    result = bpy.ops.wm.open_mainfile(filepath=str(path.resolve()), load_ui=False, use_scripts=False)
    if "FINISHED" not in result:
        raise RuntimeError(f"Could not read {path.name}")
    if frame is not None:
        bpy.context.scene.frame_set(frame)
    return snapshot(bpy.context, allowed, policy=policy)


def main(args):
    parser = argparse.ArgumentParser(description="Compare two Blender files without saving either.")
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--allow", action="append", metavar="NAME", help="Editable mesh. Repeat for more.")
    parser.add_argument("--only", choices=tuple(engine.FIELDS),
                        help="Permit just this kind of edit on editable meshes. Also flags added objects.")
    parser.add_argument("--frame", type=int, help="Evaluate both files at this whole frame.")
    parser.add_argument("--report", type=Path, help="Save a new .json report. Never replaces an existing file.")
    parser.add_argument("--fail-on-review", action="store_true", help="Exit 2 if any meshes need review.")
    opts = parser.parse_args(args)
    if opts.report and opts.report.suffix.lower() != ".json":
        raise ValueError("Give the report a .json extension.")
    before = read_file(opts.before, opts.allow, opts.frame, opts.only or "any")
    if not before["objects"]:
        raise ValueError("No meshes in the baseline view layer.")
    result = engine.compare(before, read_file(opts.after, None, opts.frame))
    print(engine.summary(result), flush=True)
    if opts.report:
        with opts.report.open("x", encoding="utf-8") as f:
            f.write(engine.encode(result))
    if opts.fail_on_review and result["review_count"]:
        raise SystemExit(2)


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
