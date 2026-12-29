# SPDX-License-Identifier: GPL-3.0-or-later
"""Read evaluated meshes in the current view layer. No operators or edits."""
import hashlib
import json
import numpy as np

from .engine import FORMAT, RESTRICTED_FORMAT, check_snapshot

MIN_AREA = 1e-12


def read_array(items, field, width=1, dtype=np.int32):
    out = np.empty(len(items) * width, dtype=dtype)
    if len(out):
        items.foreach_get(field, out)
    return out


def signature(*parts):
    digest = hashlib.blake2b(digest_size=16)
    for part in parts:
        if isinstance(part, np.ndarray):
            block = memoryview(part).cast("B")
        else:
            block = json.dumps(part, ensure_ascii=False).encode("utf-8")
        digest.update(len(block).to_bytes(8, "little"))
        digest.update(block)
    return digest.hexdigest()


def mesh_data(obj, mesh):
    nv, ne, nf = len(mesh.vertices), len(mesh.edges), len(mesh.polygons)
    xyz = read_array(mesh.vertices, "co", 3, np.float32)
    edges = read_array(mesh.edges, "vertices", 2)
    starts = read_array(mesh.polygons, "loop_start")
    vi = read_array(mesh.loops, "vertex_index")
    ei = read_array(mesh.loops, "edge_index")
    if not np.isfinite(xyz).all():
        raise ValueError(f"Invalid coordinates on {obj.name}")
    # Every loop uses one edge. Two faces with the same starting vertex
    # on their common edge travel in the same direction.
    uses = np.bincount(ei, minlength=ne)
    forward = np.bincount(ei[vi == edges[::2][ei]], minlength=ne)
    incident = np.bincount(edges, minlength=nv)
    area = read_array(mesh.polygons, "area", dtype=np.float32)
    uv_parts = [mesh.uv_layers.active_index]
    for layer in mesh.uv_layers:
        uv_parts.extend((layer.name, layer.active_render, read_array(layer.uv, "vector", 2, np.float32)))
    slots = [s.material.name_full if s.material else None for s in obj.material_slots]
    assignments = read_array(mesh.polygons, "material_index")
    # A uniform slot is independent of face count, e.g. deleting a face
    # from a one-material cube must not suggest the artist changed paint.
    if assignments.size and np.all(assignments == assignments[0]):
        assignments = int(assignments[0])
    return {
        "vertices": nv, "edges": ne, "faces": nf,
        "boundary": int(np.count_nonzero(uses == 1)),
        "wire": int(np.count_nonzero(uses == 0)),
        "loose": int(np.count_nonzero(incident == 0)),
        "overused": int(np.count_nonzero(uses > 2)),
        "winding": int(np.count_nonzero((uses == 2) & (forward != 1))),
        "flat": int(np.count_nonzero(area <= MIN_AREA)),
        "geometry": signature(xyz, edges, starts, vi, ei),
        "materials": signature(slots, assignments),
        "uv": signature(*uv_parts),
        "transform": [float(v) for row in obj.matrix_world for v in row],
        "visibility": [obj.hide_viewport, obj.hide_render, obj.original.hide_get()],
    }


def snapshot(context, allowed=None, *, policy="any"):
    if context.mode != "OBJECT":
        raise ValueError("Switch to Object Mode first.")
    if context.scene.frame_subframe:
        raise ValueError("Choose a whole frame before recording or comparing.")
    context.view_layer.update()
    deps = context.evaluated_depsgraph_get()
    found = {}
    for original in context.view_layer.objects:
        if original.type != "MESH":
            continue
        if original.name in found:
            raise ValueError(f"Duplicate name across libraries: {original.name}")
        obj = original.evaluated_get(deps)
        mesh = obj.to_mesh(preserve_all_data_layers=True, depsgraph=deps)
        if mesh is None:
            raise ValueError(f"Couldn't read mesh for {original.name}")
        try:
            found[original.name] = mesh_data(obj, mesh)
        finally:
            obj.to_mesh_clear()
    if allowed is not None:
        if not allowed:
            raise ValueError("Select at least one editable mesh.")
        missing = set(allowed) - set(found)
        if missing:
            raise ValueError("Unknown editable mesh: " + ", ".join(sorted(missing)))
    return check_snapshot({
        **({"format": FORMAT} if policy == "any" else
           {"format": RESTRICTED_FORMAT, "policy": policy}),
        "frame": context.scene.frame_current,
        "scene": context.scene.name, "view_layer": context.view_layer.name,
        "allowed": sorted(set(allowed)) if allowed is not None else None,
        "objects": found,
    })
