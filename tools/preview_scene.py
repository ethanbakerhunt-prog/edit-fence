# SPDX-License-Identifier: GPL-3.0-or-later
"""Blender half of the disposable demo. Always start this through preview.py."""
from pathlib import Path
import os
import sys
import bpy

if "--" not in sys.argv or bpy.data.filepath:
    raise RuntimeError("Use preview.py in a fresh process.")
folder = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
if not folder.name.startswith("fence-demo-") or str(folder) != os.getenv("BLENDER_USER_RESOURCES"):
    raise RuntimeError("Use preview.py to make a temporary workspace.")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import edit_fence
from tools.preview_view import viewports, frame_car
from edit_fence import engine, panel, scan


def load(side):
    result = bpy.ops.wm.open_mainfile(filepath=str(folder / (side + ".blend")), load_ui=False, use_scripts=False)
    if "FINISHED" not in result:
        raise RuntimeError("Cannot load " + side)


# Keep the disposable session out of the artist's recovery directory.
bpy.context.preferences.filepaths.temporary_directory = str(folder)
bpy.context.preferences.view.show_splash = False
load("before")
baseline = scan.snapshot(bpy.context, ["Mirror"])
load("after")
edit_fence.register()
panel.Session.reset(baseline)
if bpy.ops.edit_fence.compare() != {"FINISHED"}:
    raise RuntimeError("Comparison failed")
print(engine.summary(panel.Session.report), flush=True)
if panel.Session.report["review_count"] != 2:
    raise RuntimeError("Unexpected demo results. Check the installed Blender version.")


def refresh_sidebar():
    # Give the newly selected tab a second redraw after the layout update.
    for area in viewports(bpy.context.window_manager):
        area.tag_redraw()


def show_sidebar():
    # A newly opened region may need a redraw before it accepts a category.
    for area in viewports(bpy.context.window_manager):
        region = next((r for r in area.regions if r.type == "UI"), None)
        if region and hasattr(region, "active_panel_category"):
            try:
                window = next(w for w in bpy.context.window_manager.windows if w.screen == area.id_data)
                with bpy.context.temp_override(window=window, area=area, region=region):
                    region.active_panel_category = "Edit Fence"
                    print("Sidebar:", region.active_panel_category, flush=True)
                    region.tag_redraw()
                    area.tag_redraw()
            except (TypeError, RuntimeError, AttributeError, StopIteration) as exc:
                print("Select Edit Fence in the 3D View sidebar.", exc, flush=True)
    bpy.app.timers.register(refresh_sidebar, first_interval=.2)
    return None


def setup_view():
    areas = list(viewports(bpy.context.window_manager))
    if not areas:
        return .2
    for area in areas:
        frame_car(area)
    bpy.app.timers.register(show_sidebar, first_interval=.5)
    return None


if not bpy.app.background:
    bpy.app.timers.register(setup_view, first_interval=.1)
