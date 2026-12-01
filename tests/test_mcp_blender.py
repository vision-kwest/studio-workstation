"""Exercise optional Blender MCP setup with native-path and launcher fixtures."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/mcp/blender-prepare.py"
ADDON = b'ADDON_PROTOCOL_VERSION = 17\n# bundled release\n'


class BlenderMCPTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="studio-blender-mcp-")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.addons = self.root / "native-user-scripts/addons"
        self.addons.mkdir(parents=True)
        self.source = self.root / "shared/addon.py"
        self.source.parent.mkdir()
        self.source.write_bytes(ADDON)
        self.target = self.addons / "blender_mcp.py"
        self.preferences = self.root / "native-user-config/userpref.blend"
        self.preferences.parent.mkdir()
        self.preferences.write_bytes(b"existing Blender preferences")
        self.bpy = SimpleNamespace(utils=SimpleNamespace(
            user_resource=Mock(return_value=str(self.addons)), refresh_script_paths=Mock()))
        self.addon_utils = SimpleNamespace(check=Mock(return_value=(False, False)),
                                          enable=Mock(return_value=object()))
        modules = {"bpy": self.bpy, "addon_utils": self.addon_utils}
        spec = importlib.util.spec_from_file_location("blender_prepare", SCRIPT)
        self.prepare = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, modules):
            spec.loader.exec_module(self.prepare)
        self.prepare.SOURCE = self.source

    def test_fresh_user_and_repeat_preserve_preferences_and_enable_session(self):
        self.prepare.prepare()
        self.assertEqual(self.target.read_bytes(), ADDON)
        self.bpy.utils.user_resource.assert_called_with("SCRIPTS", path="addons", create=True)
        self.addon_utils.enable.assert_called_once_with(
            "blender_mcp", default_set=False, persistent=True)
        before = self.target.stat()
        self.addon_utils.check.return_value = (False, True)
        self.prepare.prepare()
        self.assertEqual(self.target.stat().st_mtime_ns, before.st_mtime_ns)
        self.assertEqual(self.target.stat().st_ino, before.st_ino)
        self.assertEqual(self.preferences.read_bytes(), b"existing Blender preferences")
        self.addon_utils.enable.assert_called_once()
        self.assertEqual(list(self.addons.iterdir()), [self.target])

    def test_modified_matching_addon_is_enabled_without_replacement(self):
        modified = ADDON + b"# user customization\n"
        self.target.write_bytes(modified)
        self.prepare.prepare()
        self.assertEqual(self.target.read_bytes(), modified)
        self.addon_utils.enable.assert_called_once()

    def test_conflicting_addon_is_preserved_without_activation(self):
        for content in (b"ADDON_PROTOCOL_VERSION = 16\n", b"unrelated user file\n"):
            with self.subTest(content=content):
                self.target.write_bytes(content)
                with self.assertRaisesRegex(RuntimeError, "Preserved incompatible addon"):
                    self.prepare.prepare()
                self.assertEqual(self.target.read_bytes(), content)
                self.addon_utils.enable.assert_not_called()

    def test_missing_package_and_enable_failure_do_not_write_preferences(self):
        self.source.unlink()
        self.prepare.prepare()
        self.bpy.utils.user_resource.assert_not_called()
        self.assertFalse(self.target.exists())
        self.source.write_bytes(ADDON)
        self.addon_utils.enable.return_value = None
        with self.assertRaisesRegex(RuntimeError, "Could not enable"):
            self.prepare.prepare()
        self.assertEqual(self.preferences.read_bytes(), b"existing Blender preferences")
        self.addon_utils.enable.return_value = object()
        self.prepare.prepare()  # A failed activation can retry without reinstalling.

    def test_concurrent_install_keeps_the_winner_and_removes_temporary_file(self):
        winner = ADDON + b"# installed by another launch\n"

        def competing_install(_source, destination):
            destination.write_bytes(winner)
            raise FileExistsError()

        with patch.object(self.prepare.os, "link", side_effect=competing_install):
            self.prepare.prepare()
        self.assertEqual(self.target.read_bytes(), winner)
        self.assertEqual(list(self.addons.iterdir()), [self.target])

    def test_entrypoint_reports_failure_on_stderr_without_aborting_blender(self):
        self.target.write_bytes(b"ADDON_PROTOCOL_VERSION = 16\n")
        source = SCRIPT.read_text().replace("/studio/apps/mcp/blender/current/addon.py", str(self.source))
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.dict(sys.modules, {"bpy": self.bpy, "addon_utils": self.addon_utils}), \
                contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            exec(compile(source, str(SCRIPT), "exec"), {"__name__": "__main__"})
        self.assertEqual(stdout.getvalue(), "")
        self.assertIn("Preserved incompatible addon", stderr.getvalue())
        self.assertEqual(self.preferences.read_bytes(), b"existing Blender preferences")

    def test_wrapper_preserves_native_arguments_exit_and_optional_setup(self):
        shared = self.root / "shared"
        native = shared / "apps/blender/current/blender"
        native.parent.mkdir(parents=True)
        native.write_text(f"#!{sys.executable}\nimport json, os, sys\n"
                          "print(json.dumps([sys.argv[1:], os.environ.get('BLENDERMCP_NO_UPDATE_CHECK')]))\n"
                          "sys.exit(7)\n")
        native.chmod(0o755)
        wrapper = self.root / "BLENDER"
        wrapper.write_text((ROOT / "scripts/studio-shell/BLENDER").read_text().replace(
            "/studio", str(shared)))
        helper = shared / "apps/mcp/blender/blender-prepare.py"
        package = helper.parent / "current/addon.py"
        arguments = ["--background", "scene with spaces.blend", "--python-expr", "print('literal $()')"]
        for installed in (False, True):
            with self.subTest(installed=installed):
                if installed:
                    package.parent.mkdir(parents=True)
                    package.write_bytes(ADDON)
                    helper.write_text("# fixture\n")
                result = subprocess.run(["/bin/sh", str(wrapper), *arguments], env={"PATH": "/usr/bin:/bin"},
                                        capture_output=True, text=True, timeout=10)
                self.assertEqual(result.returncode, 7, result.stderr)
                observed, updates = json.loads(result.stdout)
                self.assertEqual(observed, (["--python", str(helper)] if installed else []) + arguments)
                self.assertEqual(updates, "1" if installed else None)
                self.assertEqual(result.stderr, "")


if __name__ == "__main__":
    unittest.main()
