"""Exercise Desktop selection with real processes/listeners, without ComfyUI or a GPU."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SOURCE = Path(__file__).resolve().parents[1] / "scripts/mcp/comfy-mcp"


class ComfyMcp(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.launcher = self.root / "mcp/comfy-mcp"
        binaries = self.launcher.parent / "current/venv/bin"
        binaries.mkdir(parents=True)
        self.launcher.write_text(f"#!{sys.executable}\n" + SOURCE.read_text().split("\n", 1)[1])
        self.launcher.chmod(0o755)
        for program in ("comfy", "comfy-mcp"):
            executable = binaries / program
            executable.write_text(f"#!{sys.executable}\nimport json, os, sys\n"
                                  "print(json.dumps({'program': sys.argv[0], 'args': sys.argv[1:], "
                                  "'url': os.environ.get('COMFY_LOCAL_URL'), "
                                  "'remote': os.environ.get('COMFYUI_URL'), "
                                  "'telemetry': os.environ.get('COMFY_NO_TELEMETRY'), "
                                  "'engine': os.environ.get('COMFY_BIN')}))\n")
            executable.chmod(0o755)
        self.env = {**os.environ, "HOME": str(self.root / "home with spaces")}
        # Isolate Desktop state without losing dependencies installed in the
        # parent interpreter's user site (CI installs psutil there).
        self.env["PYTHONPATH"] = os.pathsep.join(str(Path(path).resolve()) for path in sys.path)
        self.env.pop("STUDIO_COMFY_MCP_CLI", None)
        for key, relative in (("XDG_CONFIG_HOME", "config"), ("XDG_DATA_HOME", "data"),
                              ("XDG_STATE_HOME", "state")):
            self.env[key] = str(self.root / relative)
        self.settings = self.root / "config/comfyui-desktop-2/settings.json"
        self.catalog = self.root / "data/comfyui-desktop-2/installations.json"
        self.locks = self.root / "state/comfyui-desktop-2/port-locks"
        self.records = []

    def invoke(self, *arguments, cli=True):
        env = {**self.env, **({"STUDIO_COMFY_MCP_CLI": "1"} if cli else {})}
        return subprocess.run([str(self.launcher), *arguments], env=env, capture_output=True,
                              text=True, timeout=5)

    def register(self, name):
        install = self.root / name
        (install / "ComfyUI").mkdir(parents=True)
        record = {"id": name, "name": name, "sourceId": "standalone", "installPath": str(install)}
        self.records.append(record)
        self.catalog.parent.mkdir(parents=True, exist_ok=True)
        self.catalog.write_text(json.dumps(self.records))
        self.select(record)
        return record

    def select(self, record):
        self.settings.parent.mkdir(parents=True, exist_ok=True)
        self.settings.write_text(json.dumps({"autoLaunchOnStartup": record["id"]}))

    def start_backend(self, record):
        workspace = Path(record["installPath"]) / "ComfyUI"
        main = workspace / "main.py"
        main.write_text("import socket, sys\ns = socket.socket()\ns.bind(('127.0.0.1', 0))\n"
                        "s.listen()\nprint(s.getsockname()[1], flush=True)\nsys.stdin.readline()\n")
        process = subprocess.Popen([sys.executable, "-s", "ComfyUI/main.py"], cwd=workspace.parent, text=True,
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        def stop():
            if process.poll() is None:
                process.terminate()
            process.communicate(timeout=5)

        self.addCleanup(stop)
        port = int(process.stdout.readline())
        self.locks.mkdir(parents=True, exist_ok=True)
        lock = self.locks / f"port-{port}.json"
        lock.write_text(json.dumps({"pid": process.pid, "installationName": record["name"],
                                    "timestamp": 0}))
        return process, port, lock

    def test_registration_and_version_do_not_require_desktop(self):
        for arguments, cli, executable in (((), False, "comfy-mcp"), (("--version",), True, "comfy")):
            result = self.invoke(*arguments, cli=cli)
            self.assertEqual(result.returncode, 0, result.stderr)
            actual = json.loads(result.stdout)
            self.assertEqual(Path(actual["program"]).name, executable)
            self.assertEqual(actual["args"], list(arguments))
            self.assertEqual(actual["telemetry"], "1")
        self.assertFalse(self.settings.exists())
        self.assertFalse(self.catalog.exists())

    def test_selected_instance_and_live_port_are_resolved_for_every_call(self):
        first = self.register("First instance")
        _, first_port, _ = self.start_backend(first)
        second = self.register("Second instance")
        _, second_port, _ = self.start_backend(second)
        self.env.update(COMFYUI_URL="http://wrong-host:8188", COMFY_LOCAL_URL="http://127.0.0.1:9")
        for record, port in ((first, first_port), (second, second_port)):
            self.select(record)
            before = {path: path.read_bytes() for path in (self.settings, self.catalog)}
            result = self.invoke("--json", "--where", "local", "env")
            self.assertEqual(result.returncode, 0, result.stderr)
            actual = json.loads(result.stdout)
            self.assertEqual(actual["url"], f"http://127.0.0.1:{port}")
            self.assertIsNone(actual["remote"])
            self.assertEqual(actual["args"], ["--workspace", str(Path(record["installPath"]) / "ComfyUI"),
                                               "--json", "--where", "local", "env"])
            self.assertEqual(before, {path: path.read_bytes() for path in before})

    def test_stale_wrong_process_and_wrong_port_locks_never_fall_back(self):
        selected = self.register("Selected")
        (Path(selected["installPath"]) / "ComfyUI/main.py").touch()
        other = self.register("Other")
        process, port, lock = self.start_backend(other)
        self.select(selected)
        lock.write_text(json.dumps({"pid": process.pid, "installationName": selected["name"]}))
        cases = ("wrong workspace", "dead process", "malformed lock", "invalid PID", "wrong port")
        for case in cases:
            if case == "dead process":
                process.terminate()
                process.communicate(timeout=5)
            elif case == "malformed lock":
                lock.write_text("[")
            elif case == "invalid PID":
                lock.write_text(json.dumps({"pid": True, "installationName": selected["name"]}))
            elif case == "wrong port":
                process, port, lock = self.start_backend(selected)
                lock.rename(self.locks / f"port-{port + 1 if port < 65535 else port - 1}.json")
            with self.subTest(case=case):
                result = self.invoke("--json", "jobs", "ls")
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")
                self.assertIn("stopped or ambiguous", result.stderr)

    def test_two_live_copies_of_selected_installation_are_ambiguous(self):
        record = self.register("Selected")
        self.start_backend(record)
        self.start_backend(record)
        result = self.invoke("--json", "run", "--workflow", "safe.json")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertIn("ambiguous", result.stderr)

    def test_missing_or_invalid_selection_is_a_tool_error(self):
        record = self.register("Selected")
        self.start_backend(record)
        for contents in ("{}", "[", '{"autoLaunchOnStartup":"missing"}'):
            self.settings.write_text(contents)
            result = self.invoke("--json", "env")
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(result.stdout, "")
            self.assertIn("select a valid local", result.stderr)
        self.catalog.unlink()
        self.assertNotEqual(self.invoke("--json", "env").returncode, 0)


if __name__ == "__main__":
    unittest.main()
