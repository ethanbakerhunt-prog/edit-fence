# SPDX-License-Identifier: GPL-3.0-or-later
"""Run from the project root with python3 -m unittest discover -s tests."""
import unittest
from copy import deepcopy

from edit_fence import engine


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        mesh = dict.fromkeys(engine.COUNTS, 0)
        mesh.update(vertices=8, edges=12, faces=6, geometry="a"*32, materials="b"*32,
                    uv="c"*32, visibility=[False]*3,
                    transform=[int(i % 5 == 0) for i in range(16)])
        self.before = dict(format=engine.FORMAT, frame=1, scene="Car", view_layer="Layer",
                           allowed=["Mirror"], objects={"Mirror": mesh, "Wheel": deepcopy(mesh)})
        self.after = deepcopy(self.before)
        self.after["allowed"] = None

    def test_missing_scope_rejected_at_load(self):
        del self.before["allowed"]
        with self.assertRaisesRegex(ValueError, "Invalid Edit Fence snapshot"):
            engine.check_snapshot(self.before)

    def test_explicit_unrestricted_scope(self):
        self.before["allowed"] = None
        self.after["objects"]["Wheel"]["transform"][3] = 1
        report = engine.compare(self.before, self.after)
        self.assertEqual((report["review_count"], report["unchanged"]), (0, 1))

    def test_wheel_and_mirror(self):
        self.after["objects"]["Wheel"]["transform"][3:12:4] = [-.32, -.42, .38]
        self.after["objects"]["Mirror"].update(faces=5, boundary=4, geometry="d"*32)
        report = engine.compare(self.before, self.after)
        self.assertEqual((report["review_count"], report["unchanged"]), (2, 0))
        mirror, wheel = report["objects"]
        self.assertEqual(mirror["review"], ["Boundary edges: 0 → 4"])
        self.assertEqual(wheel["review"], ["Outside allowed selection"])
        self.assertEqual(wheel["delta_xyz"], [-.32, -.42, .38])

    def test_matching_snapshots(self):
        report = engine.compare(self.before, self.after)
        self.assertEqual(report["objects"], [])
        self.assertEqual(report["unchanged"], 2)

    def restrict(self, policy):
        self.before.update(format=engine.RESTRICTED_FORMAT, policy=policy)

    def test_every_rule_against_every_field(self):
        edits = dict(geometry="d"*32, materials="e"*32, uv="f"*32,
                     transform=[2]+[0]*15, visibility=[True,False,False])
        self.assertEqual(set(engine.POLICIES), set(edits) | {"any"})
        for policy in edits:
            self.restrict(policy)
            for key, value in edits.items():
                with self.subTest(policy=policy, field=key):
                    after = deepcopy(self.after)
                    after["objects"]["Mirror"][key] = value
                    report = engine.compare(self.before, after)
                    self.assertEqual(report["review_count"], int(policy != key))
                    self.assertEqual(report["policy"], policy)
                    self.assertEqual(report["objects"][0]["changed"], [key])

    def test_same_object_collateral_damage(self):
        self.restrict("materials")
        self.after["objects"]["Mirror"].update(materials="d"*32, geometry="e"*32)
        report = engine.compare(self.before, self.after)
        self.assertEqual(report["objects"][0]["review"], ["Unexpected: Geometry"])
        self.assertEqual(report["format"], engine.RESTRICTED_REPORT)
        self.assertIn("Rule: Materials only", engine.summary(report))

    def test_scope_overrides_permitted_field(self):
        self.restrict("materials")
        self.after["objects"]["Wheel"]["materials"] = "d"*32
        item, = engine.compare(self.before, self.after)["objects"]
        self.assertEqual(item["review"], ["Outside allowed selection"])

    def test_geometry_rule_preserves_quality_checks(self):
        self.restrict("geometry")
        self.after["objects"]["Mirror"].update(geometry="d"*32, boundary=4)
        item, = engine.compare(self.before, self.after)["objects"]
        self.assertEqual(item["review"], ["Boundary edges: 0 → 4"])

    def test_restricted_all_meshes_protects_inventory(self):
        self.restrict("uv")
        self.before["allowed"] = None
        self.after["objects"]["New"] = self.after["objects"].pop("Wheel")
        report = engine.compare(self.before, self.after)
        self.assertEqual(report["review_count"], 2)
        self.assertEqual(report["unchanged"], 1)

    def test_legacy_baseline_still_allows_additions(self):
        self.before["allowed"] = None
        self.after["objects"]["New"] = deepcopy(self.after["objects"]["Wheel"])
        report = engine.compare(self.before, self.after)
        self.assertEqual(report["review_count"], 0)
        self.assertEqual(report["format"], engine.REPORT_FORMAT)
        self.assertNotIn("policy", report)

    def test_broken_rule_never_turns_into_any_edit(self):
        for rule in (None, "any", "unknown", [], 0):
            self.restrict(rule)
            with self.assertRaises(ValueError):
                engine.check_snapshot(self.before)
        del self.before["policy"]
        with self.assertRaises(ValueError):
            engine.check_snapshot(self.before)
        self.before.update(format=engine.FORMAT, policy="materials")
        with self.assertRaises(ValueError):
            engine.check_snapshot(self.before)
