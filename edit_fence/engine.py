# SPDX-License-Identifier: GPL-3.0-or-later
"""Pure comparison rules. No Blender state or scene mutation here."""

import json

FORMAT = "edit-fence/snapshot/1"
REPORT_FORMAT = "edit-fence/report/1"
# A v1 reader would silently ignore a restriction stored as an extra field.
RESTRICTED_FORMAT = "edit-fence/snapshot/2"
RESTRICTED_REPORT = "edit-fence/report/2"
TOLERANCE = 1e-6
METRICS = {
    "boundary": "Boundary edges",
    "wire": "Wire edges",
    "loose": "Isolated vertices",
    "overused": "Edges with 3+ faces",
    "winding": "Winding conflicts",
    "flat": "Near-zero area faces",
}
COUNTS = ("vertices", "edges", "faces", *METRICS)
FIELDS = {
    "geometry": "Geometry",
    "transform": "World transform",
    "materials": "Material assignments",
    "uv": "UV layers",
    "visibility": "Visibility flags",
}
POLICIES = {
    "any": "Any edit",
    "materials": "Materials only",
    "uv": "UVs only",
    "transform": "Transforms only",
    "geometry": "Geometry only",
    "visibility": "Visibility only",
}


def encode(data):
    return json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False) + "\n"


def check_snapshot(data):
    """Validate external JSON before using its values in a comparison or the UI."""
    error = ValueError("Invalid Edit Fence snapshot. Record a new baseline.")
    if not isinstance(data, dict) or data.get("format") not in (FORMAT, RESTRICTED_FORMAT):
        raise ValueError("Choose an Edit Fence snapshot, not a report or .blend file.")
    if data["format"] == RESTRICTED_FORMAT:
        if not isinstance(data.get("policy"), str) or data["policy"] not in FIELDS:
            raise ValueError("Missing or unknown edit restriction. Record a new baseline.")
    elif "policy" in data:
        raise ValueError("A v1 snapshot cannot contain an edit restriction.")
    objects = data.get("objects")
    allowed = data.get("allowed")
    if "allowed" not in data or not isinstance(objects, dict) or type(data.get("frame")) is not int:
        raise error
    if not all(isinstance(data.get(k), str) and data[k] for k in ("scene", "view_layer")):
        raise error
    if allowed is not None and not (
        isinstance(allowed, list) and allowed and all(isinstance(n, str) and n in objects for n in allowed)
    ):
        raise error
    for name, item in objects.items():
        if not isinstance(name, str) or not name or "\0" in name or not isinstance(item, dict):
            raise error
        if any(type(item.get(k)) is not int or not 0 <= item[k] < 2**40 for k in COUNTS):
            raise error
        if any(not isinstance(item.get(k), str) or len(item[k]) != 32
               for k in ("geometry", "materials", "uv")):
            raise error
        mat = item.get("transform")
        if not isinstance(mat, list) or len(mat) != 16 or not all(
                type(v) in (float, int) and abs(v) <= 3.5e38 for v in mat):
            raise error
        flags = item.get("visibility")
        if not isinstance(flags, list) or len(flags) != 3 or not all(type(v) is bool for v in flags):
            raise error
    return data


def changes(old, new):
    result = []
    for key in FIELDS:
        if key == "transform":
            if any(abs(x - y) > TOLERANCE for x, y in zip(old[key], new[key])):
                result.append(key)
        elif old[key] != new[key]:
            result.append(key)
    # Counts can differ independently of fingerprints in imported snapshots.
    if "geometry" not in result and any(old[k] != new[k] for k in COUNTS):
        result.insert(0, "geometry")
    return result


def compare(before, after):
    """The baseline holds the allowlist. None means all edits are in scope."""
    check_snapshot(before)
    check_snapshot(after)
    for key, label in (("frame", "frame"), ("scene", "scene"), ("view_layer", "view layer")):
        if before[key] != after[key]:
            raise ValueError(f"Use the same {label} as the baseline ({before[key]}).")
    left, right = before["objects"], after["objects"]
    allowed = None if before["allowed"] is None else set(before["allowed"])
    policy = before.get("policy", "any")
    rows = []
    for name in sorted(left.keys() | right.keys()):
        old, new = left.get(name), right.get(name)
        if old is None:
            kind, changed = "added", []
        elif new is None:
            kind, changed = "missing", []
        else:
            changed = changes(old, new)
            if not changed:
                continue
            kind = "changed"
        reasons = []
        outside = allowed is not None and name not in allowed
        if outside:
            reasons.append("Outside allowed selection")
        elif policy != "any" and kind == "added":
            reasons.append("New object outside edit rule")
        elif policy != "any":
            unexpected = [FIELDS[key] for key in changed if key != policy]
            if unexpected:
                reasons.append("Unexpected: " + ", ".join(unexpected))
        if kind == "missing":
            reasons.append("Missing or renamed")
        if new:
            if new["faces"] == 0 and (not old or old["faces"] > 0):
                reasons.append("No faces left" if old else "No faces")
            for metric, label in METRICS.items():
                previous = old[metric] if old else 0
                if new[metric] > previous:
                    reasons.append(f"{label}: {previous} → {new[metric]}")
        delta = None
        if "transform" in changed:
            delta = [round(new["transform"][i] - old["transform"][i], 6) for i in (3, 7, 11)]
            if not any(delta):
                delta = None
        rows.append({
            "name": name, "state": kind, "outside_scope": outside,
            "changed": changed, "review": reasons, "delta_xyz": delta,
            "before": {k: old[k] for k in COUNTS} if old else None,
            "after": {k: new[k] for k in COUNTS} if new else None,
        })
    rows.sort(key=lambda row: (not row["review"], row["name"].casefold()))
    return {
        **({"format": REPORT_FORMAT} if policy == "any" else
           {"format": RESTRICTED_REPORT, "policy": policy}),
        "scene": before["scene"], "view_layer": before["view_layer"],
        "frame": before["frame"], "allowed": before["allowed"],
        "before_count": len(left), "after_count": len(right),
        "unchanged": len(left.keys() & right.keys()) - sum(r["state"] == "changed" for r in rows),
        "review_count": sum(bool(r["review"]) for r in rows), "objects": rows,
    }


def describe(row):
    if row["state"] != "changed":
        return row["state"].capitalize()
    text = ", ".join(FIELDS[k] for k in row["changed"]) or "Mesh counts"
    if row["delta_xyz"]:
        text += " (XYZ " + ", ".join(f"{v:+g}" for v in row["delta_xyz"]) + ")"
    return text


def summary(report):
    lines = [
        f"Edit Fence | frame {report['frame']} | {report['review_count']} to review, "
        f"{report['unchanged']} unchanged",
        "Allowed: " + (", ".join(report["allowed"]) if report["allowed"] else "all meshes"),
    ]
    if "policy" in report:
        lines.append("Rule: " + POLICIES[report["policy"]])
    for row in report["objects"]:
        status = "REVIEW" if row["review"] else "INFO"
        details = " / ".join([describe(row)] + row["review"])
        lines.append(f"{status} | {row['name']} | {details}")
    return "\n".join(lines)
