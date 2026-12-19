"""Exercise the real launcher and installer with a local upstream and no GPU or network."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


def fake(path, body="exit 0"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n" + body + "\n")
    path.chmod(0o755)


class TrellisTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        studio = root / "studio"
        (studio / "apps").mkdir(parents=True)
        (studio / "bin").mkdir()
        self.launcher = studio / "bin/TRELLIS"
        home = root / "test home"
        base = home / ".local/share/trellis-studio"
        self.current = base / "current"
        self.env = {"HOME": str(home), "PATH": f"{root}/bin:/usr/bin:/bin", "GIT_ALLOW_PROTOCOL": "file"}
        fake(root / "bin/id", "echo 1000")
        fake(base / "blender/blender")
        fake(base / "cuda/bin/nvcc")
        source = root / "source"
        fake(source / "UniRig/check-runtime.sh")
        fake(source / "install-studio.sh", 'echo "install $*"; exit "${FAIL_INSTALL:-0}"')
        fake(source / "start-studio.sh", 'echo "start $*"')
        fake(source / "stop-studio.sh", 'echo stop')
        fake(source / "trellis_mcp.py")
        fake(source / "engine/.studio-source.json")
        fake(source / ".venv/bin/python", 'echo "$*"')
        fake(source / ".mcp-venv/bin/python", '''
test -f "$1" && test -z "$TRELLIS_API_TOKEN$TRELLIS_API_CA_BUNDLE" || exit 1
echo "$1 $TRELLIS_API_URL"''')

        def git(*args):
            return subprocess.check_output(["git", *args], cwd=source, env=self.env, text=True).strip()

        git("init", "-q")
        git("add", ".")
        git("-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-qm", "fixture")
        revision = git("rev-parse", "HEAD")
        self.models = studio / "models/trellis" / revision
        self.install = root / "trellis/install.sh"
        self.install.parent.mkdir()
        shutil.copytree(SCRIPTS / "studio-shell", root / "studio-shell")
        script = (SCRIPTS / "trellis/install.sh").read_text().replace("/studio/", f"{studio}/")
        script = script.replace("https://github.com/yoslo59/TRELLIS-Studio.git", str(source))
        self.install.write_text(re.sub(r"revision=[0-9a-f]{40}", f"revision={revision}", script))

    def invoke(self, command, *args, status=0, **env):
        argv = ["bash", command] if command == self.install else [command]
        result = subprocess.run([*argv, *args], env={**self.env, **env}, text=True,
                                input="", capture_output=True, timeout=10)
        self.assertEqual(result.returncode, status, result.stderr)
        return result.stdout.strip()

    def test_license_requires_explicit_opt_in_and_models_are_shared(self):
        prompt = self.invoke(self.install, status=23, FAIL_INSTALL="23")
        self.assertEqual(prompt.splitlines()[0], "install --no-launch")
        for args in (["--workshop-only"], ["--accept-dinov3-license"]):
            output = self.invoke(self.install, *args)
            self.assertEqual(output.splitlines()[0], " ".join(["install", "--no-launch", *args]))
        self.assertEqual(self.invoke(self.install).splitlines()[0], "install --verify-only")
        self.assertTrue((self.current / "models").samefile(self.models / "models"))
        self.assertTrue((self.current / "UniRig/models").samefile(self.models / "unirig"))

    def test_failed_install_preserves_previous_selection_and_launcher(self):
        old = self.current.parent / "previous"
        old.mkdir()
        self.current.symlink_to(old)
        self.launcher.write_text("previous launcher")
        self.invoke(self.install, status=23, FAIL_INSTALL="23")
        self.assertTrue(self.current.samefile(old))
        self.assertEqual(self.launcher.read_text(), "previous launcher")

    def test_conflicting_model_link_is_preserved(self):
        self.invoke(self.install, "--workshop-only")
        link = self.current / "UniRig/models"
        link.unlink()
        link.symlink_to(self.models / "models")
        self.invoke(self.install, status=1)
        self.assertTrue(link.samefile(self.models / "models"))

    def test_launch_and_local_stdio(self):
        self.invoke(self.install, "--workshop-only")
        self.assertEqual(self.invoke(self.launcher), "start")
        self.assertEqual(self.invoke(self.launcher, "--no-browser"), "start --no-browser")
        self.assertEqual(self.invoke(self.launcher, "verify"), "install --verify-only")
        self.assertEqual(self.invoke(self.launcher, "stop"), "stop")
        output = self.invoke(self.launcher, "mcp", TRELLIS_PORT="8123", TRELLIS_API_URL="https://example.org",
                             TRELLIS_API_TOKEN="private", TRELLIS_API_CA_BUNDLE="private")
        self.assertEqual(output, f"{self.current.resolve()}/trellis_mcp.py http://127.0.0.1:8123")
        self.invoke(self.launcher, "mcp", TRELLIS_PORT="7860@example.org", status=2)

    def test_generate_preserves_existing_job(self):
        self.invoke(self.install)
        job = self.current.parent / "new model"
        image = job.with_suffix(".png")
        image.write_bytes(b"png")
        out = self.invoke(self.launcher, "generate", image, job)
        self.assertIn(f"worker.py {job}", out)
        self.assertEqual(json.loads((job / "settings.json").read_text())["resolution"], 512)
        image.write_bytes(b"changed")
        self.invoke(self.launcher, "generate", image, job, status=1)
        self.assertEqual((job / "input.png").read_bytes(), b"png")

    def test_generate_resolution_presets(self):
        self.invoke(self.install)
        image = self.current.parent / "reference.png"
        image.write_bytes(b"png")
        for resolution, triangles, texture in [(512, 60000, 1024), (1024, 250000, 2048)]:
            job = image.parent / str(resolution)
            self.invoke(self.launcher, "generate", image, job, str(resolution))
            settings = json.loads((job / "settings.json").read_text())
            self.assertEqual((settings["resolution"], settings["triangles"], settings["texture_size"],
                              settings["seed"], settings["steps"]), (resolution, triangles, texture, 42, 12))

    def test_invalid_resolution_leaves_no_job(self):
        self.invoke(self.install)
        job = self.current.parent / "invalid"
        image = job.with_suffix(".png")
        image.write_bytes(b"png")
        for args in [("2048",), ("",), ("1024", "extra")]:
            self.invoke(self.launcher, "generate", image, job, *args, status=2)
            self.assertFalse(job.exists())


if __name__ == "__main__":
    unittest.main()
