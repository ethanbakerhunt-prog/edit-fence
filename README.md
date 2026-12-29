# Edit Fence

**Did a paint change move a vertex?** Edit Fence lets you choose which meshes may change and what kind of edit you intend to make. It compares the result against the original and flags unexpected changes and new mesh defects. It works locally for hand edits, procedural scripts and coding agents working on copies.

[**Download Edit Fence 0.2.0 for Blender**](https://github.com/ethanbakerhunt-prog/edit-fence/releases/download/v0.2.0/edit_fence-0.2.0.zip) · [Installation](#use-it-on-your-own-scenes) · [Report an issue](https://github.com/ethanbakerhunt-prog/edit-fence/issues/new) · [Contribute](CONTRIBUTING.md)

Preview release tested in Blender 5.0.0 on macOS. Keep the downloaded ZIP intact and select it in **Preferences → Get Extensions → Install from Disk**.

| Before | After |
| :---: | :---: |
| ![Original blue model car with an intact mirror and aligned wheels](examples/before.png) | ![The front wheel has lifted off the floor and the near orange mirror is open](examples/after.png) |

In this example, only **Mirror** was meant to change. Edit Fence finds four new boundary edges on the mirror and a moved **Front wheel** outside the selection. The other 26 meshes are unchanged. [See the JSON report](examples/review.json).

[See the comparison in Blender’s sidebar](examples/sidebar.png)

## A regression this release catches

A mesh was selected for repainting. In the first version, changing its material **and moving a vertex** produced zero warnings because the object was editable. The new **Materials only** rule checks what changed inside that same object.

| Controlled edit | Objects needing review |
| --- | ---: |
| Assign a different material | 0 |
| Also displace one vertex on the same mesh | 1 |
| Also move a second, unselected object | 2 |

Both private test scenes produced these results. The larger scene had 393 mesh objects and 2,592,445 polygons. These were controlled tests on copies. [Reproduce the first two steps with a cube](#choose-a-rule) or inspect [the regression test](tests/test_engine.py).

## Try it without installing anything into Blender

Run the following from the extracted project on a computer with Blender and Python 3.9 or later.

```sh
python3 preview.py
```

The launcher uses a fresh Blender process with temporary preferences and copies of both scenes. It opens the edited car with the comparison ready. In the 3D View press **N** if the sidebar is hidden, then choose **Edit Fence**. Use the arrow beside **Front wheel** to select it. Press numpad period or use **View → Frame Selected** for a closer look. Closing this demo discards the temporary copies.

The scripts find Blender on PATH or in the standard macOS Applications folder. For a different install, set the BLENDER environment variable to the full executable path. Mac example below.

```sh
BLENDER="/Applications/Blender.app/Contents/MacOS/Blender" python3 preview.py
```

## Use it on your own scenes

1. In Blender, open **Edit → Preferences → Get Extensions** and select **Install from Disk** in the drop-down menu. Choose the extension ZIP named `edit_fence-0.2.0.zip` and enable Edit Fence. The GitHub source archive contains the whole project. If you have that archive, extract it and run `python3 verify.py` from the project root to build the extension in `dist/`.
2. Open your original file, enter **Object Mode**, and select the mesh objects you intend to change. In the 3D View press **N** and choose **Edit Fence**. Pick an **Allowed edits** rule, then click **Selected only** to record. **All meshes** applies the rule to every mesh in the active view layer.
3. Edit the model and return to Object Mode. Choose **Compare Now**. Click the selection icon to inspect a result. Use **Copy Summary** for text or **Save Report** for JSON.
4. To compare across files, use **Save Baseline** before switching files. In the second file use **Load Baseline**, then **Compare Now**. Snapshots and reports have different formats. Loading a new file clears the in-memory comparison.
5. Use **×** to discard the current baseline and start again. Recheck after each adjustment. Results describe the last manual comparison.

## Choose a rule

| Allowed edits | What can change on an editable mesh |
| --- | --- |
| Any edit (default) | All tracked fields. Keep the original behaviour for general modelling. |
| Materials only | Material slots and per-face assignments. Shader nodes and texture contents are outside this check. |
| UVs only | UV layer data and active layer settings. |
| Transforms only | World position, rotation and scale. Applying transforms can also change the mesh. |
| Geometry only | Evaluated shape and topology. A topology edit that also changes UVs or material assignments is flagged. |
| Visibility only | Object visibility flags in the viewport, active layer and render. |

All rules flag missing meshes, changes outside the selected set and increases in tracked mesh defects. A specific rule also flags added meshes, even with **All meshes**. The rule applies to every editable mesh in that baseline. To change it, record again from the original scene.

**Try a materials check.** Start with a cube. Record **Materials only → Selected only**. Assign a different material to the cube and compare. The assignment appears as information with zero warnings. Now move one vertex in Edit Mode and return to Object Mode. Compare again. Look for **Unexpected: Geometry** on the same cube. Changing only the colour of an existing shader does not change the assignment.

## Compare two saved scenes from the terminal

Run from the project root. On Linux use your local Blender executable instead of the macOS path.

```sh
"/Applications/Blender.app/Contents/MacOS/Blender" -b --factory-startup --disable-autoexec \
  --python-exit-code 1 -P tools/compare.py -- \
  examples/before.blend examples/after.blend --allow Mirror --report my-review.json
```

Repeat `--allow "Object name"` for multiple permitted meshes. Omit it to include all meshes in the rule. Add `--only materials` to flag changes other than material assignments. Other choices are `uv`, `geometry`, `transform` and `visibility`. Omit `--only` for the default rule. Use `--frame 1` to compare at the same whole frame when two files opened at different frames. The optional JSON output must be a new file. Automatic script execution in the scene is disabled. Use trusted files.

Saved baselines and reports use the original v1 format for **Any edit**. Restricted runs use v2 with an explicit `policy` field so old software cannot silently ignore a rule. The new reader accepts v1 baselines. On v2, a missing or unknown rule stops the comparison.

With `--fail-on-review`, exit code **2** means the comparison found something to review. A clean comparison returns **0**. Blender script errors return **1** with the flags above. Without that option, both clean and flagged comparisons return **0**. Invalid command-line syntax may also return 2, so check the report when integrating.

## How to interpret the findings

| Signal | What it means |
| --- | --- |
| Outside allowed selection | An unselected mesh changed, appeared or went missing. The tool flags changes after they happen. It never locks the parts. |
| Mesh quality | The count increased for boundary edges, wire edges, isolated vertices, edges with three or more faces, inconsistent winding or near-zero area faces. A mesh that loses all its faces is also flagged. |
| Transform | World matrix changed, including parent motion. XYZ shows world translation in Blender units. Rotation and scale can change without any translation. |
| Geometry | Ordered vertex positions, edges, face loops or their indices changed in the evaluated viewport mesh. |
| Materials, UVs and visibility | Changes in material slots or assignment indices, UV coordinates or layers, or per-object visibility flags. |
| Missing or renamed | The original object name no longer identifies a mesh in this view layer. A rename appears as a removal and an addition. |

The checker runs locally. It reads the active view layer and frees each temporary evaluated mesh. It never saves either source scene, uploads geometry, or runs a repair. Snapshot JSON contains mesh names, counts, transforms, flags and fingerprints. Reports include object names and changes. Review them before sharing.

### Limits of this release

- Match scene name, view layer name, frame and mesh names across files. Use the same Blender version on both sides. Excluded collections, separate instances, non-mesh objects and render-only geometry are outside the comparison.
- Boundary edges can be intentional. Only increases are flagged, so moving a hole without changing its edge count can go unflagged as a quality issue. A count is not an estimate of hole size or number.
- Ordered geometry and UV fingerprints are strict. Reindexing, a modifier, animation or small numerical differences may show a change even when the silhouette looks the same. Changing face counts can also alter per-face arrays. World matrix comparisons allow an absolute difference of 0.000001 per element. Face areas at or below 0.000000000001 in local units squared count as near zero.
- This version does not compare shader graphs, missing textures, normals stored as attributes, self-intersections, aesthetic quality or arbitrary damage within the allowed part. It can report changed UVs without telling you whether the new mapping is better.
- Running the scan is synchronous. Very dense scenes may pause Blender temporarily. The extension uses Blender's bundled NumPy and needs no network credentials.

## Verification and next steps

The 0.2.0 preview passed 13 standalone Python tests, 23 installed-extension tests and three command-line comparisons on macOS. [GitHub Actions](https://github.com/ethanbakerhunt-prog/edit-fence/actions) runs the standalone checks. The full suite below requires Blender.

The next priority is to help artists locate the affected region within a large mesh. Reports of missed changes and false alarms are particularly useful. Please include the rule, Blender version and minimal reproduction steps. Keep private scenes and identifying details out of reports.

## Development

```sh
python3 verify.py
python3 preview.py --background
```

On macOS, run `zsh Check-and-Preview.command` to run verification, check the background preview and open the disposable demo if both succeed. For just the comparison rules without Blender, run `python3 -m unittest discover -s tests -v`.

The verifier runs the standalone comparison tests, then builds and validates the extension, installs the ZIP into temporary Blender preferences, runs the integration tests, checks the two-file and identical-file examples, and confirms neither input changed. The final ZIP goes in `dist/`. The preview command above also works on a headless machine.

- `edit_fence/engine.py` holds comparison rules and snapshot validation.
- `edit_fence/scan.py` reads Blender objects, mesh metrics and fingerprints.
- `edit_fence/panel.py` provides the 3D View sidebar.
- `tools/compare.py` handles command-line comparisons.
- `tools/make_demo.py` builds the sample car from scratch. In a new process use `blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P tools/make_demo.py -- new-demo --render` with a fresh output directory.
- `tests/blender_tests.py` exercises the installed extension. Use the verifier to run it.

The manifest targets Blender 4.3 or later. Version 0.2.0 was tested on macOS with Blender 5.0.0. The earlier 0.1.0 passed background checks on Linux with Blender 4.3.2. Retesting the current build on 4.3 and other platforms is still needed.

Code and example assets are offered under [GPL-3.0-or-later](LICENSE). The package contains a copy of the same licence.
