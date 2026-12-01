#!/usr/bin/env python3
"""Enable native Unity MCP for one project, preserving existing package/config choices."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

UNITY = Path("/studio/apps/unity-cli/current/unity")
OPENCODE = Path("/studio/apps/opencode/current/opencode")
PIPELINE_VERSION = "1.0.1"


def setup(project):
    project = Path(project).resolve(strict=True)
    version = (project / "ProjectSettings/ProjectVersion.txt").read_text()
    match = re.search(r"^m_EditorVersion:\s*(\d+)\.", version, re.MULTILINE)
    if not match or int(match[1]) < 6000:
        raise ValueError("Unity MCP requires a Unity 6000.0 or newer project")
    manifest = json.loads((project / "Packages/manifest.json").read_text())
    if not isinstance(manifest, dict) or not isinstance(manifest.get("dependencies"), dict):
        raise ValueError("Packages/manifest.json must contain a dependencies object")
    installed = "com.unity.pipeline" in manifest["dependencies"]
    pin = manifest["dependencies"].get("com.unity.pipeline")
    if installed and pin != PIPELINE_VERSION:
        raise ValueError(f"preserving existing Unity Pipeline pin: {pin}")
    configs = [project / relative for relative in (
        "opencode.json", "opencode.jsonc", ".opencode/opencode.json", ".opencode/opencode.jsonc")
        if os.path.lexists(project / relative)]
    if len(configs) > 1:
        raise ValueError("multiple project OpenCode configs; choose one before adding Unity MCP")
    if configs and not configs[0].is_file():
        raise ValueError(f"preserving invalid OpenCode config path: {configs[0]}")
    for executable in (UNITY, OPENCODE):
        if not executable.is_file() or not os.access(executable, os.X_OK):
            raise ValueError(f"shared executable is unavailable: {executable}")
    backups = list(configs)
    if not installed:
        backups.extend(path for path in (project / "Packages/manifest.json",
                                         project / "Packages/packages-lock.json") if path.exists())
    for config in backups:
        with tempfile.NamedTemporaryFile(dir=config.parent, prefix=config.name + ".before-studio-mcp-",
                                         delete=False) as backup:
            backup.write(config.read_bytes())
            print(f"Configuration backup: {backup.name}")
    if not installed:
        subprocess.run([str(UNITY), "--non-interactive", "pipeline", "install", "--project-path",
                        str(project), "--version", PIPELINE_VERSION], cwd=project, check=True)
    subprocess.run([str(OPENCODE), "mcp", "add", "studio-unity", "--", str(UNITY), "mcp",
                    "--tool-groups", "--project-path", str(project)], cwd=project, check=True)
    print(f"Unity MCP configured for {project}. Open this project in Unity and OpenCode.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", help="existing Unity 6+ project directory")
    try:
        setup(parser.parse_args().project)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"setup-unity: {error}\n")
