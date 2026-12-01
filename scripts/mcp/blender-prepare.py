"""Enable the pinned MCP addon for this BLENDER session without saving preferences."""
import contextlib
import os
from pathlib import Path
import re
import sys
import tempfile

import addon_utils
import bpy

SOURCE = Path("/studio/apps/mcp/blender/current/addon.py")
PROTOCOL = re.compile(rb"(?m)^ADDON_PROTOCOL_VERSION\s*=\s*(\d+)")


def prepare():
    if not SOURCE.is_file():
        return
    content = SOURCE.read_bytes()
    directory = bpy.utils.user_resource("SCRIPTS", path="addons", create=True)
    if not directory:
        raise RuntimeError("Blender did not provide a user addons directory")
    target = Path(directory) / "blender_mcp.py"
    if not target.exists() and not target.is_symlink():
        # Publish a complete file without replacing another launch's install.
        with tempfile.NamedTemporaryFile(dir=directory, prefix=".studio-mcp-") as staged:
            staged.write(content)
            staged.flush()
            try:
                os.link(staged.name, target)
            except FileExistsError:
                pass
    expected, installed = PROTOCOL.search(content), PROTOCOL.search(target.read_bytes())
    if not expected or not installed or expected[1] != installed[1]:
        raise RuntimeError(f"Preserved incompatible addon at {target}; review it before updating "
                           f"from {SOURCE}")
    bpy.utils.refresh_script_paths()
    if not addon_utils.check("blender_mcp")[1]:
        if addon_utils.enable("blender_mcp", default_set=False, persistent=True) is None:
            raise RuntimeError("Could not enable blender_mcp; see the addon error above")


if __name__ == "__main__":
    # Optional app control must never prevent an ordinary Blender launch.
    try:
        with contextlib.redirect_stdout(sys.stderr):
            prepare()
    except Exception as error:
        print(f"Blender MCP: {error}", file=sys.stderr)
