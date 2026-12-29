# SPDX-License-Identifier: GPL-3.0-or-later
"""View setup for the isolated demo. No active screen is required."""


def viewports(window_manager):
    # On macOS Blender 5 may unset context.screen after open_mainfile.
    for window in window_manager.windows:
        if window.screen is not None:
            for area in window.screen.areas:
                if area.type == "VIEW_3D":
                    yield area


def frame_car(area):
    space = area.spaces.active
    space.shading.type = "SOLID"
    space.shading.color_type = "MATERIAL"
    space.shading.show_backface_culling = True
    space.shading.show_cavity = True
    space.overlay.show_extras = False
    space.overlay.show_floor = False
    space.overlay.show_cursor = False
    space.overlay.show_axis_x = space.overlay.show_axis_y = False
    space.region_3d.view_perspective = "CAMERA"
    space.region_3d.view_camera_zoom = 12
    space.region_3d.view_camera_offset = (.105, 0)
    space.show_region_ui = True
    area.tag_redraw()
