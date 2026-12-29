# SPDX-License-Identifier: GPL-3.0-or-later
"""Edit Fence, a read-only mesh comparison tool for Blender."""


def register():
    from . import panel
    panel.register()


def unregister():
    from . import panel
    panel.unregister()
