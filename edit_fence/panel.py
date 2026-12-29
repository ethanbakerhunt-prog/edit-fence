# SPDX-License-Identifier: GPL-3.0-or-later
"""3D View sidebar. Snapshots are runtime-only unless explicitly exported."""
import json
from pathlib import Path
import textwrap

import bpy
from bpy.app.handlers import persistent
from bpy.props import BoolProperty, EnumProperty, IntProperty, StringProperty
from bpy_extras.io_utils import ExportHelper, ImportHelper

from . import engine
from .scan import snapshot

RULES = [(key, label, "Check for defects and edits to other meshes" if key == "any"
          else f"Allow only changes to {engine.FIELDS[key].lower()}. Flag additions and other edits")
         for key, label in engine.POLICIES.items()]


class Session:
    before = None
    report = None
    page = 0
    show_info = False

    @classmethod
    def reset(cls, data=None):
        cls.before = data
        cls.report = None
        cls.page = 0
        cls.show_info = False


@persistent
def on_load(_unused):
    Session.reset()


def redraw(context):
    for window in context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == "VIEW_3D":
                area.tag_redraw()


class EF_OT_record(bpy.types.Operator):
    bl_idname = "edit_fence.record"
    bl_label = "Record Before"
    bl_description = "Record all meshes. Selection mode flags changes outside the selected mesh objects"
    limited: BoolProperty(default=False)
    policy: EnumProperty(items=RULES, default="any", options={"SKIP_SAVE"})

    def execute(self, context):
        allowed = [o.name for o in context.selected_objects if o.type == "MESH"] if self.limited else None
        try:
            data = snapshot(context, allowed, policy=self.policy)
            if not data["objects"]:
                raise ValueError("No meshes in this view layer.")
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        Session.reset(data)
        redraw(context)
        return {"FINISHED"}


class EF_OT_compare(bpy.types.Operator):
    bl_idname = "edit_fence.compare"
    bl_label = "Compare Now"
    bl_description = "Compare the current evaluated meshes with the baseline. This leaves your scene intact"

    @classmethod
    def poll(cls, context):
        return Session.before is not None

    def execute(self, context):
        Session.reset(Session.before)
        try:
            Session.report = engine.compare(Session.before, snapshot(context))
            Session.show_info = Session.report["review_count"] == 0
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        finally:
            redraw(context)
        return {"FINISHED"}


class EF_OT_clear(bpy.types.Operator):
    bl_idname = "edit_fence.clear"
    bl_label = "Clear Baseline"
    bl_description = "Forget this in-memory baseline and comparison. Saved files are untouched"

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        Session.reset()
        redraw(context)
        return {"FINISHED"}


class EF_OT_select(bpy.types.Operator):
    bl_idname = "edit_fence.select"
    bl_label = "Select Object"
    bl_description = "Select this mesh in the current layer, leaving hidden objects hidden"
    target: StringProperty()

    def execute(self, context):
        obj = context.view_layer.objects.get(self.target)
        if context.mode != "OBJECT" or not obj or obj not in context.selectable_objects:
            self.report({"WARNING"}, "Check Object Mode, visibility and selection locks.")
            return {"CANCELLED"}
        for other in list(context.selected_objects):
            other.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj
        return {"FINISHED"}


class EF_OT_write(bpy.types.Operator, ExportHelper):
    bl_idname = "edit_fence.write"
    bl_label = "Save JSON"
    bl_description = "Save a new snapshot or report JSON file. Does not write to the .blend"
    filename_ext = ".json"
    filter_glob: StringProperty(default="*.json", options={"HIDDEN"})
    is_report: BoolProperty(default=False, options={"HIDDEN"})

    def invoke(self, context, event):
        self.filepath = "changes.report.json" if self.is_report else "before.ef.json"
        return ExportHelper.invoke(self, context, event)

    def execute(self, context):
        data = Session.report if self.is_report else Session.before
        try:
            dest = Path(bpy.path.abspath(self.filepath))
            if not data or dest.suffix.lower() != ".json":
                raise ValueError("Choose a .json file for an available snapshot or report.")
            dest.write_text(engine.encode(data), encoding="utf-8")
        except (OSError, ValueError) as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        self.report({"INFO"}, f"Saved {dest.name}")
        return {"FINISHED"}


class EF_OT_load(bpy.types.Operator, ImportHelper):
    bl_idname = "edit_fence.load"
    bl_label = "Load Baseline"
    bl_description = "Load a previously exported Edit Fence snapshot (.ef.json)"
    filename_ext = ".json"
    filter_glob: StringProperty(default="*.json", options={"HIDDEN"})

    def execute(self, context):
        try:
            source = Path(bpy.path.abspath(self.filepath))
            if source.stat().st_size > 64 * 1024 * 1024:
                raise ValueError("Snapshot exceeds 64 MiB.")
            data = engine.check_snapshot(json.loads(source.read_text(encoding="utf-8")))
        except (OSError, ValueError, RecursionError) as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        Session.reset(data)
        redraw(context)
        return {"FINISHED"}


class EF_OT_copy(bpy.types.Operator):
    bl_idname = "edit_fence.copy"
    bl_label = "Copy Summary"
    bl_description = "Copy the full comparison as plain text for review or pasting into Codex"

    def execute(self, context):
        if not Session.report:
            return {"CANCELLED"}
        context.window_manager.clipboard = engine.summary(Session.report)
        self.report({"INFO"}, "Copied comparison")
        return {"FINISHED"}


class EF_OT_navigate(bpy.types.Operator):
    bl_idname = "edit_fence.navigate"
    bl_label = "Browse Changes"
    bl_description = "Switch page or toggle ordinary edits"
    step: IntProperty(default=0)

    def execute(self, context):
        if self.step == 0:
            Session.show_info = not Session.show_info
            Session.page = 0
        else:
            Session.page = max(0, Session.page + self.step)
        redraw(context)
        return {"FINISHED"}


def wrapped(layout, text, width):
    lines = layout.column(align=True)
    for s in textwrap.wrap(text, width=width):
        lines.label(text=s)


class EF_PT_main(bpy.types.Panel):
    bl_label = "Edit Fence"
    bl_idname = "EF_PT_main"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "Edit Fence"

    def draw(self, context):
        layout = self.layout
        width = max(16, int(context.region.width / (context.preferences.system.ui_scale or 1.0) / 7.6) - 8)
        before, report = Session.before, Session.report
        if context.mode != "OBJECT":
            layout.label(text="Switch to Object Mode", icon="INFO")
            return
        if before is None:
            layout.label(text="1    Record before editing")
            box = layout.box()
            box.label(text="Allowed edits")
            box.prop(context.window_manager, "edit_fence_policy", text="")
            policy = context.window_manager.edit_fence_policy
            wrapped(box, "Which meshes may change?", width)
            col = box.column(align=True)
            col.scale_y = 1.25
            count = sum(o.type == "MESH" for o in context.selected_objects)
            row = col.row(align=True)
            row.enabled = bool(count)
            selected = row.operator("edit_fence.record", text=f"Selected only ({count})", icon="RESTRICT_SELECT_OFF")
            selected.limited = True
            selected.policy = policy
            all_meshes = col.operator("edit_fence.record", text="All meshes", icon="MESH_DATA")
            all_meshes.limited = False
            all_meshes.policy = policy
            layout.separator()
            layout.operator("edit_fence.load", icon="FILE_FOLDER")
            wrapped(layout, "Either choice checks every mesh. Selection mode also flags edits to other parts.", width)
            return
        box = layout.box()
        row = box.row(align=True)
        number = len(before["objects"])
        noun = "mesh" if number == 1 else "meshes"
        row.label(text=f"{number} {noun}  |  Frame {before['frame']}", icon="CHECKMARK")
        row.operator("edit_fence.clear", text="", icon="X")
        allowed = before["allowed"]
        scope = "All meshes" if allowed is None else ", ".join(allowed[:3])
        if allowed and len(allowed) > 3:
            scope += f" (+{len(allowed) - 3})"
        wrapped(box, "Editable: " + scope, width)
        if "policy" in before:
            wrapped(box, "Rule: " + engine.POLICIES[before["policy"]], width)
        box.operator("edit_fence.write", text="Save Baseline", icon="FILE_TICK").is_report = False
        if not report:
            wrapped(layout, "2    Make your edits, then compare. Save the baseline before opening a different file.", width)
        row = layout.row()
        row.scale_y = 1.35
        row.operator("edit_fence.compare", icon="FILE_REFRESH")
        if not report:
            return
        count = report["review_count"]
        layout.label(text=f"Last check: {count} to review", icon="ERROR" if count else "CHECKMARK")
        diff_count = len(report["objects"])
        wrapped(layout, f"{diff_count} changed · {report['unchanged']} unchanged", width)
        rows = report["objects"]
        if len(rows) > count and count:
            label = "Show only warnings" if Session.show_info else "Show all differences"
            layout.operator("edit_fence.navigate", text=label, icon="FILTER").step = 0
        if not Session.show_info:
            rows = [r for r in rows if r["review"]]
        per_page = 5
        pages = max(1, (len(rows) + per_page - 1) // per_page)
        page = min(Session.page, pages - 1)
        if pages > 1:
            bar = layout.row(align=True)
            prev = bar.row(align=True)
            prev.enabled = page > 0
            prev.operator("edit_fence.navigate", text="", icon="TRIA_LEFT").step = -1
            bar.label(text=f"Page {page + 1} / {pages}")
            nxt = bar.row(align=True)
            nxt.enabled = page + 1 < pages
            nxt.operator("edit_fence.navigate", text="", icon="TRIA_RIGHT").step = 1
        for item in rows[page * per_page : (page + 1) * per_page]:
            box = layout.box()
            row = box.row(align=True)
            parts = textwrap.wrap(item["name"], width=max(10, width - 4)) or [item["name"]]
            row.label(text=parts[0], icon="ERROR" if item["review"] else "MESH_DATA")
            for part in parts[1:]:
                box.label(text=part)
            if item["state"] != "missing":
                row.operator("edit_fence.select", text="", icon="RESTRICT_SELECT_OFF").target = item["name"]
                if item["delta_xyz"]:
                    wrapped(box, ", ".join(engine.FIELDS[k] for k in item["changed"]), width)
                    wrapped(box, "XYZ " + ", ".join(f"{v:+g}" for v in item["delta_xyz"]), width)
                else:
                    wrapped(box, engine.describe(item), width)
            for reason in item["review"]:
                wrapped(box, reason, width)
        col = layout.column(align=True)
        col.operator("edit_fence.copy", icon="COPYDOWN")
        col.operator("edit_fence.write", text="Save Report", icon="EXPORT").is_report = True


CLASSES = (EF_OT_record, EF_OT_compare, EF_OT_clear, EF_OT_select, EF_OT_write,
           EF_OT_load, EF_OT_copy, EF_OT_navigate, EF_PT_main)


def register():
    bpy.types.WindowManager.edit_fence_policy = EnumProperty(
        name="Allowed edits", items=RULES, default="any", options={"SKIP_SAVE"})
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.app.handlers.load_post.append(on_load)


def unregister():
    if on_load in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(on_load)
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
    del bpy.types.WindowManager.edit_fence_policy
    Session.reset()
