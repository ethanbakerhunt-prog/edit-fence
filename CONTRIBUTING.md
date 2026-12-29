# Testing Edit Fence

The most useful report is a small example of a change that Edit Fence missed or flagged incorrectly. A cube, plane or two linked objects are ideal. Keep client files and private scenes on your computer.

## Report a result

- Give the Blender version, operating system and Edit Fence version.
- Name the rule and whether you used **Selected only** or **All meshes**.
- List the steps from a new scene, including any modifiers, linked objects or hidden collections.
- Describe what you expected and what appeared. Remove project names and paths from any pasted summary or screenshot.

## Run the checks

From the source folder with Python 3.9 or newer, run the following commands.

```sh
python3 -m unittest discover -s tests -v
python3 verify.py
python3 preview.py --background
python3 preview.py
```

The first command needs only Python. The verifier runs it again and tests a fresh build in a separate Blender profile. Set the BLENDER environment variable to the executable if needed. Never run the integration script inside your working scene. It removes test objects between cases.

For changes to the extension, add a failing test that demonstrates the problem before fixing it. Use the standalone tests for report logic and the Blender tests for real meshes, operators and saved files. Avoid changes to the two car fixtures unless the example itself is being updated.

## Check the interface

1. Open the disposable preview. The car and Edit Fence sidebar should be visible without a setup dialog. If automatic tab selection is unavailable, press **N** in the 3D View and choose **Edit Fence**.
2. Expect 28 meshes, 26 unchanged and two warnings. Select **Front wheel** with the arrow. Check the reported translation of −0.32, −0.42, +0.38. Select **Mirror** and check that the boundary edge count went from zero to four.
3. Run **Compare Now** again. Both warnings should remain. Clear the baseline and try the materials example in the README on a disposable object.
4. Check the same scene against itself. A stable scene should return no changes. Record any exceptions, including the frame, view layer and modifier settings.

## Before a release

Test the packaged ZIP on the oldest supported Blender and a current version. Note the exact environments actually tested. Confirm install, disable and re-enable, save and load a baseline, and check both command-line exit paths. Review the ZIP contents and public examples for private data. Record known limitations and give credit only for work actually contributed.
