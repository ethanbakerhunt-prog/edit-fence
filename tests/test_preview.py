# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from types import SimpleNamespace as Stub

from tools.preview_view import frame_car, viewports


class PreviewTests(unittest.TestCase):
    def test_setup_without_active_screen(self):
        space = Stub(shading=Stub(), overlay=Stub(), region_3d=Stub())
        view = Stub(type="VIEW_3D", spaces=Stub(active=space), tag_redraw=lambda: None)
        window = Stub(screen=Stub(areas=[Stub(type="OUTLINER"), view]))
        manager = Stub(windows=[Stub(screen=None), window])
        self.assertEqual(list(viewports(manager)), [view])
        frame_car(view)
        self.assertTrue(space.show_region_ui)
        self.assertEqual(space.region_3d.view_perspective, "CAMERA")

    def test_before_window_creation(self):
        self.assertEqual(list(viewports(Stub(windows=[]))), [])
