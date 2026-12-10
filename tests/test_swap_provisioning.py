"""Offline integration checks for desktop swap, guest boot, and CLI validation."""
import configparser
import email
import email.policy
import re
import shlex
import subprocess
from pathlib import Path
from unittest import mock

import pytest

from runtime import readiness_lifetime, render_workstation
from scripts import studio_workstation_cli as cli
from userdata_helpers import guest_script, standalone_commands

ROOT = Path(__file__).resolve().parents[1]


def unit_from_shell(shell, destination):
    match = re.search(r"cat > " + re.escape(destination) + r" <<'([^']+)'\n(.*?)\n\1", shell, re.S)
    assert match, destination
    unit = configparser.ConfigParser(interpolation=None)
    unit.read_string(match[2])
    return unit


@pytest.mark.parametrize("profile", ["cpu", "gpu"])
def test_desktop_userdata_preserves_sources_and_orders_swap_before_res(profile):
    data = render_workstation.render(
        render_workstation.PINNED_GPU_BUCKET, render_workstation.PINNED_GPU_PREFIX,
        "w" * 31, profile, rez_version_id="v" * 160, rez_sha256="a" * 64)
    assert len(data.encode()) <= 16384
    mime = email.message_from_string(data, policy=email.policy.default)
    wrapper = next(part.get_content() for part in mime.walk() if part.get_content_type() == "text/x-shellscript")
    shell = standalone_commands(data)
    for script in (wrapper, shell):
        subprocess.run(["bash", "-n"], input=script, text=True, check=True, capture_output=True)
    assert "/bin/bash -ex /root/bootstrap/studio-standalone-setup.sh '${AWS::Region}'" in wrapper
    assert "${AWS::Region}" not in shell and '-a "$1"' in shell
    for source, target in (("studio_swap.py", "studio-swap"), ("setup_workstation_software.sh", "studio-software-setup")):
        embedded = guest_script(shell, "/usr/local/sbin/" + target)
        assert embedded.encode() == (ROOT / "scripts" / source).read_bytes()
    assert shell.index("systemctl enable --now studio-swap.service") < shell.index(
        "/bin/bash scripts/virtual-desktop-host/linux/install.sh")
    assert "- [scripts-user, always]" in data  # Preserve upstream reboot continuation.

    unit = unit_from_shell(shell, "/etc/systemd/system/studio-swap.service")
    assert {"systemd-remount-fs.service", "systemd-udev-trigger.service"} <= set(unit["Unit"]["After"].split())
    assert {"swap.target", "display-manager.service", "dcvserver.service"} <= set(unit["Unit"]["Before"].split())
    assert unit["Unit"]["DefaultDependencies"] == "no"
    assert unit["Service"]["Type"] == "oneshot" and unit["Service"]["RemainAfterExit"] == "yes"
    assert unit["Service"]["ExecStart"] == "/usr/local/sbin/studio-swap"
    assert unit["Install"]["WantedBy"] == "swap.target"
    assert not any("network" in value or "efs" in value for value in unit["Unit"].values())
    dropin = unit_from_shell(shell, "/etc/systemd/system/$unit.service.d/10-studio-swap.conf")
    assert "for unit in gdm3 dcvserver; do" in shell
    assert dropin["Unit"]["Requires"] == dropin["Unit"]["After"] == "studio-swap.service"


@pytest.mark.parametrize("gpu", [False, True])
@pytest.mark.parametrize("provisioned,exit_code", [(False, 1), (True, 0), (True, 1), (True, None)])
def test_readiness_checks_new_swap_without_breaking_existing_workstations(tmp_path, gpu, provisioned, exit_code):
    unit, helper, trace = (tmp_path / name for name in ("unit", "helper", "trace"))
    if provisioned:
        unit.touch()
    if exit_code is not None:
        helper.write_text(f'#!/bin/sh\nprintf "%s" "$*" > {shlex.quote(str(trace))}\nexit {exit_code}\n')
        helper.chmod(0o700)
    probe = next(check for check in readiness_lifetime.checks(gpu) if "studio-swap --check" in check)
    probe = probe.replace("/etc/systemd/system/studio-swap.service", shlex.quote(str(unit))).replace(
        "/usr/local/sbin/studio-swap", shlex.quote(str(helper)))
    result = subprocess.run(["bash", "-eu", "-c", probe + "\necho READY"], capture_output=True, text=True)
    expected_ready = not provisioned or exit_code == 0
    assert (result.returncode == 0) == expected_ready
    assert ("READY" in result.stdout) == expected_ready
    if provisioned and exit_code is not None:
        assert trace.read_text() == "--check"
    else:
        assert not trace.exists()


@pytest.mark.parametrize("size", [60, 79])
def test_cpu_small_root_disk_rejected_before_render_or_aws(size, capsys):
    with mock.patch.object(cli, "run") as run, mock.patch.object(cli, "aws") as aws:
        with pytest.raises(SystemExit):
            cli.main(["create", "--name", "swap-size-test", "--profile", "cpu", "--disk-size", str(size), "--quiet"])
    assert "at least 80 GiB" in capsys.readouterr().err
    run.assert_not_called()
    aws.assert_not_called()


@pytest.mark.parametrize("profile,size", [("cpu", 80), ("gpu", 60), ("publisher", 30)])
def test_supported_profile_disk_minimum_still_validates(profile, size, capsys):
    args = ["create", "--name", "swap-size-test", "--profile", profile, "--disk-size", str(size), "--dry-run", "--quiet"]
    if profile == "publisher":
        args += ["--security-group-id", "sg-0123456789abcdef0"]
    with mock.patch.object(cli, "run") as run, mock.patch.object(cli, "aws") as aws:
        cli.main(args)
    assert any("validate-template" in call.args[0] for call in run.call_args_list)
    assert "DRY RUN" in capsys.readouterr().out
    aws.assert_not_called()
