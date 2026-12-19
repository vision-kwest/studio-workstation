"""Run the installer against isolated storage and command fakes, without package downloads."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
NATIVE = f"#!{sys.executable}\n" + '''import json, os, sys
from pathlib import Path
args = sys.argv[1:]
with Path(os.environ["MCP_TEST_LOG"]).open("a") as log:
    log.write(json.dumps([Path(sys.argv[0]).name, *args]) + "\\n")
if args[:2] == ["-m", "venv"]:
    python = Path(args[2]) / "bin/python"
    python.parent.mkdir(parents=True, exist_ok=True)
    python.write_bytes(Path(__file__).read_bytes())
    python.chmod(0o755)
elif args[:3] == ["-m", "pip", "install"]:
    sys.exit(int(os.environ.get("MCP_TEST_PIP_FAILURE", "0")))
elif args[:3] == ["-m", "pip", "check"]:
    pass
elif args[:1] == ["-c"]:
    Path(args[-1]).write_text("bundled addon\\n")
elif Path(sys.argv[0]).name != "opencode":
    sys.exit("Unexpected fake command")
'''


def executable(path, content=NATIVE):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    path.chmod(0o755)


class McpInstallerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="studio-mcp-install-")
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.studio = self.root / "studio"
        self.target = self.studio / "apps/mcp/blender/2.4.0"
        self.current = self.target.parent / "current"
        self.log = self.root / "calls.jsonl"
        for directory in ("mcp", "studio-shell"):
            shutil.copytree(ROOT / "scripts" / directory, self.root / "scripts" / directory)
        self.script = self.root / "scripts/mcp/install.sh"
        self.script.write_text(self.script.read_text().replace("/studio/", f"{self.studio}/"))
        executable(self.root / "bin/id", "#!/bin/sh\nprintf '1000\\n'\n")
        executable(self.root / "bin/python3")
        executable(self.studio / "apps/opencode/current/opencode")
        executable(self.studio / "apps/blender/current/blender", "#!/bin/sh\nexit 0\n")
        self.config = self.studio / "apps/opencode/config/opencode.json"
        self.config.parent.mkdir()
        self.config.write_text('{"user_setting":true}\n')
        self.env = {"PATH": f"{self.root}/bin:/usr/bin:/bin", "MCP_TEST_LOG": str(self.log),
                    "XDG_CONFIG_HOME": str(self.root / "private")}

    def invoke(self, *args):
        return subprocess.run(["bash", str(self.script), *args], env=self.env, capture_output=True,
                              text=True, timeout=15)

    def calls(self):
        return [json.loads(line) for line in self.log.read_text().splitlines()] if self.log.exists() else []

    def activate(self):
        executable(self.target / "venv/bin/python")
        (self.target / "addon.py").write_text("existing addon\n")
        self.current.symlink_to(self.target.name)

    def test_trellis_only_requires_launcher_before_modifying_config(self):
        result = self.invoke("--trellis-only")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("TRELLIS Studio launcher", result.stderr)
        self.assertFalse(list(self.studio.rglob("*.before-studio-mcp.*")))
        self.assertEqual(self.calls(), [])

    def test_trellis_only_registers_stdio_without_other_app_changes(self):
        launcher = self.studio / "bin/TRELLIS"
        executable(launcher)
        executable(self.studio / "apps/comfy-desktop/current/Comfy-Desktop.AppImage")
        result = self.invoke("--trellis-only")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.calls(), [
            ["opencode", "mcp", "add", "studio-trellis", "--global", "--", str(launcher), "mcp"]
        ])
        self.assertFalse(self.target.exists())
        self.assertFalse((self.studio / "bin/BLENDER").exists())

    def test_default_registers_trellis_alongside_blender_when_installed(self):
        executable(self.studio / "bin/TRELLIS")
        result = self.invoke()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual({call[3] for call in self.calls() if call[0] == "opencode"},
                         {"studio-trellis", "studio-blender"})

    def test_root_and_nested_configs_stop_before_package_or_config_writes(self):
        nested = self.config.parent / ".opencode/opencode.jsonc"
        nested.parent.mkdir()
        nested.write_text("// private settings\n{}\n")
        before = {path: path.read_bytes() for path in (self.config, nested)}
        result = self.invoke()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("competing OpenCode configs", result.stderr)
        self.assertEqual(before, {path: path.read_bytes() for path in before})
        self.assertEqual(self.calls(), [])
        self.assertFalse(list(self.studio.rglob("*.before-studio-mcp.*")))
        self.assertFalse((self.studio / "bin/OPENCODE").exists())

    def test_sole_nested_shared_config_is_preserved_before_seeding_or_install(self):
        self.config.unlink()
        for name in ("opencode.json", "opencode.jsonc"):
            with self.subTest(name=name):
                nested = self.config.parent / ".opencode" / name
                nested.parent.mkdir(exist_ok=True)
                content = b'{"model":"custom/model","mcp":{"servers":{}}}\n'
                nested.write_bytes(content)
                before = nested.stat()
                result = self.invoke()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("nested shared OpenCode config", result.stderr)
                self.assertEqual(nested.read_bytes(), content)
                self.assertEqual(nested.stat().st_mtime_ns, before.st_mtime_ns)
                self.assertFalse(self.config.exists())
                self.assertEqual(self.calls(), [])
                self.assertFalse(list(self.studio.rglob("*.before-studio-mcp.*")))
                self.assertFalse((self.studio / "bin/OPENCODE").exists())
                self.assertFalse(self.target.exists())
                nested.unlink()

    def test_inactive_install_failure_keeps_previous_current(self):
        old = self.target.parent / "old"
        old.mkdir(parents=True)
        sentinel = old / "keep"
        sentinel.write_bytes(b"working environment")
        self.current.symlink_to("old")
        self.env["MCP_TEST_PIP_FAILURE"] = "23"
        result = self.invoke()
        self.assertEqual(result.returncode, 23, result.stderr)
        self.assertEqual(self.current.resolve(), old)
        self.assertEqual(sentinel.read_bytes(), b"working environment")
        self.assertFalse((self.target / "requirements.txt").exists())
        self.assertTrue(any(call[1:4] == ["-m", "pip", "install"] for call in self.calls()))
        self.assertFalse(any(call[0] == "opencode" for call in self.calls()))

    def test_completed_active_environment_is_reused_without_install(self):
        self.activate()
        lock = self.target / "requirements.txt"
        lock.write_bytes((ROOT / "scripts/mcp/blender-requirements.txt").read_bytes())
        before = {path: path.read_bytes() for path in self.target.rglob("*") if path.is_file()}
        result = self.invoke()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([call for call in self.calls() if call[0] != "opencode"],
                         [["python", "-m", "pip", "check"]])
        self.assertEqual([call[3] for call in self.calls() if call[0] == "opencode"], ["studio-blender"])
        self.assertEqual(before, {path: path.read_bytes() for path in self.target.rglob("*") if path.is_file()})

    def test_incomplete_or_different_active_lock_preserves_environment(self):
        self.activate()
        for contents in (None, "different pins\n"):
            with self.subTest(lock=contents):
                if contents is not None:
                    (self.target / "requirements.txt").write_text(contents)
                before = {path: path.read_bytes() for path in self.target.rglob("*") if path.is_file()}
                result = self.invoke()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("Preserved active environment", result.stderr)
                self.assertEqual(self.current.resolve(), self.target)
                self.assertEqual(self.calls(), [])
                self.assertEqual(before, {path: path.read_bytes() for path in self.target.rglob("*") if path.is_file()})


if __name__ == "__main__":
    unittest.main()
