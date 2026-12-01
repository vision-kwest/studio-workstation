"""Validate the native Unity MCP setup without launching applications or using the network."""
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1] / "scripts/mcp/setup-unity.py"
SPEC = importlib.util.spec_from_file_location("setup_unity", SOURCE)
setup_unity = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(setup_unity)


class UnityMcpTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.project = Path(temporary.name) / "project with spaces"
        (self.project / "ProjectSettings").mkdir(parents=True)
        (self.project / "Packages").mkdir()
        self.version = self.project / "ProjectSettings/ProjectVersion.txt"
        self.version.write_text("m_EditorVersion: 6000.3.29f1\n")
        self.manifest = self.project / "Packages/manifest.json"
        self.manifest.write_text('{"dependencies":{"some.existing.package":"2.0"}}')
        executable = Path(temporary.name) / "native-cli"
        executable.write_text("#!/bin/sh\nexit 99\n")
        executable.chmod(0o755)
        for name in ("UNITY", "OPENCODE"):
            mock = patch.object(setup_unity, name, executable)
            mock.start()
            self.addCleanup(mock.stop)

    def test_install_and_registration_target_resolved_project(self):
        alias = self.project.parent / "project-link"
        alias.symlink_to(self.project)
        original = self.manifest.read_bytes()
        with patch.object(setup_unity.subprocess, "run") as run:
            setup_unity.setup(alias)
        install, register = run.call_args_list
        self.assertEqual(install.args[0][1:], ["--non-interactive", "pipeline", "install",
            "--project-path", str(self.project), "--version", "1.0.1"])
        self.assertEqual(register.args[0][1:5], ["mcp", "add", "studio-unity", "--"])
        self.assertEqual(register.args[0][-4:], ["mcp", "--tool-groups", "--project-path", str(self.project)])
        self.assertTrue(all(call.kwargs == {"cwd": self.project, "check": True} for call in run.call_args_list))
        self.assertEqual(self.manifest.read_bytes(), original)

    def test_matching_pin_skips_install_and_backs_up_jsonc_symlink(self):
        self.manifest.write_text(json.dumps({"dependencies": {"com.unity.pipeline": "1.0.1"}}))
        original = '// keep comment\n{"model":"local","mcp":{"servers":{"other":{}}}}\n'
        target = self.project.parent / "user-config.jsonc"
        target.write_text(original)
        config = self.project / "opencode.jsonc"
        config.symlink_to(target)
        with patch.object(setup_unity.subprocess, "run") as run:
            setup_unity.setup(self.project)
        self.assertEqual(run.call_count, 1)
        self.assertTrue(config.is_symlink())
        self.assertEqual(target.read_text(), original)
        backup, = self.project.glob("opencode.jsonc.before-studio-mcp-*")
        self.assertEqual(backup.read_text(), original)

    def test_invalid_projects_and_different_pins_do_not_invoke_native_tools(self):
        cases = [("2022.3.1f1", {"dependencies": {}}), ("6000.3.29f1", []),
                 ("6000.3.29f1", {"dependencies": {"com.unity.pipeline": "1.1.0"}}),
                 ("6000.3.29f1", {"dependencies": {"com.unity.pipeline": None}})]
        for version, manifest in cases:
            with self.subTest(version=version, manifest=manifest):
                self.version.write_text(f"m_EditorVersion: {version}\n")
                self.manifest.write_text(json.dumps(manifest))
                before = self.manifest.read_bytes()
                with patch.object(setup_unity.subprocess, "run") as run, self.assertRaises(ValueError):
                    setup_unity.setup(self.project)
                run.assert_not_called()
                self.assertEqual(self.manifest.read_bytes(), before)

    def test_ambiguous_configs_are_untouched_before_package_install(self):
        for name in ("opencode.json", "opencode.jsonc"):
            (self.project / name).write_text("{}")
        with patch.object(setup_unity.subprocess, "run") as run, self.assertRaisesRegex(ValueError, "multiple"):
            setup_unity.setup(self.project)
        run.assert_not_called()
        self.assertFalse(list(self.project.glob("*.before-studio-mcp-*")))


if __name__ == "__main__":
    unittest.main()
