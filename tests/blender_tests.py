# SPDX-License-Identifier: GPL-3.0-or-later
"""Integration tests loaded from the actual extension ZIP in temporary preferences."""
from pathlib import Path
import json
import sys
import tempfile
import unittest
from types import SimpleNamespace

import addon_utils
import bmesh
import bpy

if not bpy.app.background:
    raise RuntimeError("Use verify.py to run this in a separate Blender process.")
addon = addon_utils.enable("bl_ext.user_default.edit_fence", default_set=False)
if not addon:
    raise RuntimeError("Could not enable the installed extension")
from bl_ext.user_default.edit_fence import engine, panel, scan

ctx = bpy.context
ops = bpy.ops.edit_fence


def mesh(name, points, faces=(), edges=()):
    data = bpy.data.meshes.new(name)
    data.from_pydata(points, edges, faces)
    data.update()
    obj = bpy.data.objects.new(name, data)
    ctx.scene.collection.objects.link(obj)
    return obj


def remove_face(obj):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.faces.ensure_lookup_table()
    bm.faces.remove(bm.faces[0])
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def row(result, name):
    return next(r for r in result["objects"] if r["name"] == name)


class TestEditFence(unittest.TestCase):
    def setUp(self):
        for obj in list(ctx.scene.objects):
            bpy.data.objects.remove(obj, do_unlink=True)
        ctx.scene.frame_set(1)
        bpy.ops.mesh.primitive_cube_add()
        self.obj = ctx.object
        self.obj.name = "Mirror"
        self.obj.data.materials.append(bpy.data.materials.new("Paint"))
        self.before = scan.snapshot(ctx, ["Mirror"])
        panel.Session.reset()

    def test_clean_cube_and_identical(self):
        item = self.before["objects"]["Mirror"]
        self.assertEqual((item["vertices"], item["faces"]), (8, 6))
        self.assertTrue(all(item[k] == 0 for k in engine.METRICS))
        self.assertEqual(engine.compare(self.before, scan.snapshot(ctx))["objects"], [])

    def test_allowed_move_is_info(self):
        self.obj.location.x = 1
        result = engine.compare(self.before, scan.snapshot(ctx))
        self.assertEqual(result["review_count"], 0)
        self.assertEqual(row(result, "Mirror")["delta_xyz"], [1,0,0])

    def test_geometry_with_equal_counts(self):
        self.obj.data.vertices[0].co.x += .1
        self.obj.data.update()
        found = row(engine.compare(self.before, scan.snapshot(ctx)), "Mirror")
        self.assertIn("geometry", found["changed"])

    def test_unchanged_open_plane(self):
        plane = mesh("Intentional plane", [(0,0,0),(1,0,0),(1,1,0),(0,1,0)], [(0,1,2,3)])
        before = scan.snapshot(ctx)
        self.assertEqual(before["objects"][plane.name]["boundary"], 4)
        plane.location.z += 1
        self.assertEqual(engine.compare(before, scan.snapshot(ctx))["review_count"], 0)

    def test_new_hole_no_spurious_material_warning(self):
        remove_face(self.obj)
        item = row(engine.compare(self.before, scan.snapshot(ctx)), "Mirror")
        self.assertEqual(item["after"]["boundary"], 4)
        self.assertEqual(item["review"], ["Boundary edges: 0 → 4"])
        self.assertNotIn("materials", item["changed"])

    def test_missing_object(self):
        bpy.data.objects.remove(self.obj, do_unlink=True)
        found = row(engine.compare(self.before, scan.snapshot(ctx)), "Mirror")
        self.assertEqual(found["state"], "missing")
        self.assertTrue(found["review"])

    def test_added_and_renamed(self):
        self.obj.name = "New Mirror"
        result = engine.compare(self.before, scan.snapshot(ctx))
        self.assertEqual(row(result, "Mirror")["state"], "missing")
        self.assertTrue(row(result, "New Mirror")["outside_scope"])

    def test_empty_wire_and_isolated(self):
        mesh("Wire", [(0,0,0),(1,0,0),(2,1,1)], edges=[(0,1)])
        mesh("Empty", [])
        result = engine.compare(self.before, scan.snapshot(ctx))
        wire = row(result, "Wire")["after"]
        self.assertEqual((wire["loose"], wire["wire"]), (1,1))
        self.assertIn("No faces", row(result, "Empty")["review"])

    def test_winding_and_crossing(self):
        points = [(0,0,0),(1,0,0),(1,1,0),(1,-1,0),(0,0,1)]
        mesh("Winding", points, [(0,1,2),(0,1,3)])
        mesh("Crowded", points, [(0,1,2),(1,0,3),(1,0,4)])
        data = scan.snapshot(ctx)["objects"]
        self.assertEqual(data["Winding"]["winding"], 1)
        self.assertEqual(data["Crowded"]["overused"], 1)

    def test_zero_area(self):
        mesh("Flat", [(0,0,0),(1,0,0),(2,0,0)], [(0,1,2)])
        self.assertEqual(scan.snapshot(ctx)["objects"]["Flat"]["flat"], 1)

    def test_material_and_uv(self):
        self.obj.data.materials[0] = bpy.data.materials.new("Copper")
        self.obj.data.uv_layers.active.uv[0].vector.x += .05
        self.obj.data.update()
        info = row(engine.compare(self.before, scan.snapshot(ctx)), "Mirror")
        self.assertEqual(set(info["changed"]), {"materials", "uv"})

    def test_material_slot_indices(self):
        self.obj.data.materials.append(bpy.data.materials.new("Glass"))
        first = scan.snapshot(ctx)
        self.obj.data.polygons[1].material_index = 1
        self.obj.data.update()
        self.assertEqual(row(engine.compare(first, scan.snapshot(ctx)), "Mirror")["changed"], ["materials"])

    def test_hidden_for_render(self):
        self.obj.hide_render = True
        self.assertIn("visibility", row(engine.compare(self.before, scan.snapshot(ctx)), "Mirror")["changed"])

    def test_parent_motion(self):
        parent = bpy.data.objects.new("Root", None)
        ctx.scene.collection.objects.link(parent)
        self.obj.parent = parent
        parent.location.z = 6
        item = row(engine.compare(self.before, scan.snapshot(ctx)), "Mirror")
        self.assertEqual(item["delta_xyz"], [0,0,6])

    def test_modifier_evaluated_and_released(self):
        count = len(bpy.data.meshes)
        mod = self.obj.modifiers.new("Detail", "SUBSURF")
        mod.levels = 1
        for _ in range(3):
            result = scan.snapshot(ctx)
            self.assertEqual(result["objects"]["Mirror"]["faces"], 24)
        self.assertEqual(len(bpy.data.meshes), count)
        self.assertEqual(len(self.obj.data.polygons), 6)

    def test_edit_mode_refused(self):
        bpy.ops.object.mode_set(mode="EDIT")
        try:
            with self.assertRaises(ValueError):
                scan.snapshot(ctx)
        finally:
            bpy.ops.object.mode_set(mode="OBJECT")

    def test_mismatched_frame_and_unknown_selection(self):
        ctx.scene.frame_set(8)
        with self.assertRaises(ValueError):
            engine.compare(self.before, scan.snapshot(ctx))
        with self.assertRaises(ValueError):
            scan.snapshot(ctx, ["Ghost"])
        with self.assertRaises(ValueError):
            scan.snapshot(ctx, [])

    def test_bad_snapshot_rejected(self):
        for bad in (None, [], {}, {"format":engine.REPORT_FORMAT}, dict(self.before,allowed=["Ghost"])):
            with self.assertRaises(ValueError):
                engine.check_snapshot(bad)
        self.before["objects"]["Mirror"]["transform"][0] = float("nan")
        with self.assertRaises(ValueError):
            engine.check_snapshot(self.before)

    def test_visibility_outside_selection(self):
        obj = self.obj.copy()
        obj.name = "Fender"
        ctx.scene.collection.objects.link(obj)
        baseline = scan.snapshot(ctx, ["Mirror"])
        obj.hide_set(True)
        item = row(engine.compare(baseline, scan.snapshot(ctx)), "Fender")
        self.assertTrue(item["outside_scope"])
        self.assertIn("visibility", item["changed"])

    def test_sidebar_draw_logic_and_icons(self):
        # Check layout paths and operator/icon IDs on this version of Blender.
        # The actual visual fit is a separate GUI test.
        icons = bpy.types.UILayout.bl_rna.functions["operator"].parameters["icon"].enum_items.keys()
        labels = []
        class Layout:
            def prop(self, owner, key, **kw): getattr(owner, key)
            def row(self, **kw): return self
            def column(self, **kw): return self
            def box(self): return self
            def separator(self): pass
            def label(self, text="", icon="NONE"):
                labels.append(text)
                if icon not in icons:
                    raise ValueError(icon)
            def operator(self, name, **kw):
                rna = getattr(ops, name.split(".")[1]).get_rna_type()
                kw.setdefault("text", rna.name)
                self.label(**kw)
                return SimpleNamespace()

        view = SimpleNamespace(layout=Layout())
        context = SimpleNamespace(mode="OBJECT", region=SimpleNamespace(width=245),
                                  preferences=ctx.preferences, selected_objects=ctx.selected_objects,
                                  window_manager=ctx.window_manager)
        panel.EF_PT_main.draw(view, context)
        ops.record(limited=True)
        panel.EF_PT_main.draw(view, context)
        remove_face(self.obj)
        for i in range(6):
            mesh("New" + str(i), [])
        ops.compare()
        panel.EF_PT_main.draw(view, context)
        ops.navigate(step=1)
        panel.EF_PT_main.draw(view, context)
        self.assertIn("Page 2 / 2", labels)
        self.assertIn("Copy Summary", labels)
        self.assertIn("Mirror", labels)
        panel.on_load(None)
        self.assertIsNone(panel.Session.before)

    def test_material_rule_round_trip(self):
        self.assertEqual(ctx.window_manager.edit_fence_policy, "any")
        self.assertEqual(ops.record(limited=True, policy="materials"), {"FINISHED"})
        with tempfile.TemporaryDirectory() as temp:
            path = str(Path(temp, "paint.ef.json"))
            self.assertEqual(ops.write(filepath=path, is_report=False), {"FINISHED"})
            ops.clear()
            self.assertEqual(ops.load(filepath=path), {"FINISHED"})
        self.obj.data.materials[0] = bpy.data.materials.new("Orange")
        ops.compare()
        self.assertEqual(panel.Session.report["review_count"], 0)
        self.obj.data.vertices[0].co.x += .1
        self.obj.data.update()
        ops.compare()
        self.assertEqual(panel.Session.report["policy"], "materials")
        item = row(panel.Session.report, "Mirror")
        self.assertEqual(item["review"], ["Unexpected: Geometry"])
        self.assertEqual(item["changed"], ["geometry", "materials"])

    def test_transform_rule_rejects_uv_edit(self):
        ops.record(policy="transform")
        self.obj.location.y = 2
        ops.compare()
        self.assertEqual(panel.Session.report["review_count"], 0)
        self.obj.data.uv_layers.active.uv[0].vector.y += .1
        self.obj.data.update()
        ops.compare()
        self.assertEqual(row(panel.Session.report, "Mirror")["review"], ["Unexpected: UV layers"])

    def test_sidebar_workflow(self):
        other = self.obj.copy()
        other.name = "Wheel"
        ctx.scene.collection.objects.link(other)
        other.select_set(False)
        self.assertEqual(ops.record(limited=True), {"FINISHED"})
        with tempfile.TemporaryDirectory() as temp:
            snapshot_path = str(Path(temp, "before.ef.json"))
            report_path = str(Path(temp, "changes.json"))
            self.assertEqual(ops.write(filepath=snapshot_path, is_report=False), {"FINISHED"})
            ops.clear()
            self.assertIsNone(panel.Session.before)
            ops.load(filepath=snapshot_path)
            other.location.x = -.4
            self.assertEqual(ops.compare(), {"FINISHED"})
            self.assertEqual(panel.Session.report["review_count"], 1)
            self.assertEqual(ctx.object, self.obj)
            self.assertEqual(ops.select(target="Wheel"), {"FINISHED"})
            self.assertEqual(ctx.object, other)
            ops.write(filepath=report_path, is_report=True)
            self.assertEqual(json.loads(Path(report_path).read_text()), panel.Session.report)
            other.location.x = 0
            ops.compare()
            self.assertEqual(panel.Session.report["review_count"], 0)


suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestEditFence)
outcome = unittest.TextTestRunner(verbosity=2).run(suite)
addon_utils.disable("bl_ext.user_default.edit_fence", default_set=False)
if not outcome.wasSuccessful():
    raise RuntimeError("Edit Fence integration tests failed")
