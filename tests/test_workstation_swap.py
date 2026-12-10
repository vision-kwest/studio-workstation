"""Behavioral tests use synthetic devices and small temporary files; no host swap changes."""
import json
import os
from pathlib import Path
import stat
import subprocess
from types import SimpleNamespace

import pytest

from scripts import studio_swap as swap


class NativeHost:
    def __init__(self, monkeypatch, tmp_path):
        self.path = Path("/dev/nvme9n1")
        self.disk = {"name": str(self.path), "type": "disk", "model": swap.MODEL,
                     "size": 250 * 1024**3, "mountpoints": [None]}
        self.disks = [self.disk]
        self.swaps, self.calls, self.holders = [], [], []
        self.signatures, self.headers = {}, {}
        self.config = {"/etc/fstab": "", "/etc/crypttab": ""}
        self.fstype, self.failure = "ext4", None
        self.file_uid = 0
        self.root_device = False
        self.free_bytes = 128 * 1024**2
        monkeypatch.setattr(swap, "USABLE_BYTES", 1024**2)
        monkeypatch.setattr(swap, "BACKING_BYTES", swap.USABLE_BYTES + swap.PAGE_BYTES)
        monkeypatch.setattr(swap, "HEADROOM_BYTES", 16 * 1024**2)
        monkeypatch.setattr(swap, "SWAPFILE", tmp_path / "studio" / "swapfile")
        monkeypatch.setattr(swap, "run", self.run)
        monkeypatch.setattr(os, "statvfs", lambda path: SimpleNamespace(
            f_bavail=self.free_bytes // 4096, f_frsize=4096))
        original_stat, original_iterdir, original_read = Path.stat, Path.iterdir, Path.read_text

        def fake_stat(path, *args, **kwargs):
            if path == self.path:
                return SimpleNamespace(st_mode=stat.S_IFBLK | 0o600,
                                       st_rdev=os.stat("/").st_dev + (not self.root_device))
            if str(path) in self.config:
                return SimpleNamespace(st_mode=stat.S_IFREG | 0o644)
            result = original_stat(path, *args, **kwargs)
            if path == swap.SWAPFILE:
                return SimpleNamespace(st_mode=result.st_mode, st_uid=self.file_uid,
                                       st_nlink=result.st_nlink, st_size=result.st_size, st_blocks=result.st_blocks)
            if path in swap.SWAPFILE.parents:
                fields = list(result)
                fields[0], fields[4] = stat.S_IFDIR | 0o755, 0
                return os.stat_result(fields)
            return result

        monkeypatch.setattr(Path, "stat", fake_stat)
        monkeypatch.setattr(Path, "iterdir", lambda path: iter(self.holders) if
                            str(path) == f"/sys/class/block/{self.path.name}/holders" else original_iterdir(path))
        monkeypatch.setattr(Path, "read_text", lambda path, *args, **kwargs:
                            self.config[str(path)] if str(path) in self.config else original_read(path, *args, **kwargs))

    def own(self, path=None):
        path = str(path or self.path)
        self.signatures[path] = [{"type": "swap", "label": swap.LABEL, "uuid": "synthetic-swap-uuid"}]
        self.headers[path] = {"TYPE": "swap", "LABEL": swap.LABEL, "VERSION": "1",
                              "FSSIZE": str(swap.USABLE_BYTES), "FSBLOCKSIZE": str(swap.PAGE_BYTES),
                              "UUID": "synthetic-swap-uuid"}

    def file(self, *, owned=True, sparse=False):
        swap.SWAPFILE.parent.mkdir()
        with swap.SWAPFILE.open("xb") as output:
            if sparse:
                output.truncate(swap.BACKING_BYTES)
            else:
                os.posix_fallocate(output.fileno(), 0, swap.BACKING_BYTES)
        swap.SWAPFILE.chmod(0o600)
        if owned:
            self.own(swap.SWAPFILE)

    def run(self, *args, timeout=30):
        self.calls.append((args, timeout))
        if args[0] == self.failure:
            raise RuntimeError(f"{args[0]} failed: synthetic probe/read/command error")
        if args[0] == "lsblk":
            return json.dumps({"blockdevices": self.disks})
        if args[0] == "udevadm":
            return ""
        if args[0] == "findmnt":
            return f"/ {self.fstype}\n"
        if args[0] == "wipefs":
            return json.dumps({"signatures": self.signatures.get(args[-1], [])})
        if args[0] == "blkid":
            return "\n".join(f"{key}={value}" for key, value in self.headers[args[-1]].items())
        if args[0] == "cmp":
            return ""
        if args[0] == "fallocate":
            with open(args[-1], "r+b") as output:
                os.posix_fallocate(output.fileno(), 0, int(args[2]))
            return ""
        if args[0] == "mkswap":
            self.own(args[3])
            return ""
        if args[0] == "swapon":
            if "--show" in args:
                return "\n".join(" ".join(row) for row in self.swaps)
            self.swaps = [[args[1], str(swap.USABLE_BYTES)]]
            return ""
        raise AssertionError(args)

    def writes(self):
        return [args for args, _ in self.calls if args[0] in ("mkswap", "fallocate")
                or args[0] == "swapon" and "--show" not in args]


@pytest.fixture
def host(monkeypatch, tmp_path):
    return NativeHost(monkeypatch, tmp_path)


def test_production_target_includes_one_header_page():
    assert swap.USABLE_BYTES == 53687091200
    assert swap.BACKING_BYTES == 53687091200 + os.sysconf("SC_PAGE_SIZE")
    assert swap.HEADROOM_BYTES == 16 * 1024**3


def test_blank_instance_store_before_root_reused_on_reboot_and_recreated_after_stop(host):
    host.disks.insert(0, {"name": "/dev/nvme0n1", "model": "Amazon Elastic Block Store"})
    swap.prepare()
    assert host.swaps == [[str(host.path), str(swap.USABLE_BYTES)]]
    assert [call[0][0] for call in host.calls].index("cmp") < [call[0][0] for call in host.calls].index("mkswap")
    assert [call[0][0] for call in host.calls].index("udevadm") < [call[0][0] for call in host.calls].index("lsblk")
    assert (("cmp", "--silent", "--bytes", str(swap.BACKING_BYTES), str(host.path), "/dev/zero"), 240) in host.calls
    assert host.writes()[0][-1] == str(swap.BACKING_BYTES // 1024)
    previous = host.writes()
    host.disk["mountpoints"] = ["[SWAP]"]
    swap.prepare()
    assert host.writes() == previous
    host.swaps, host.signatures, host.headers = [], {}, {}
    host.disk["mountpoints"] = [None]
    swap.prepare()
    assert len([call for call in host.writes() if call[0] == "mkswap"]) == 2


@pytest.mark.parametrize("occupied", ["root", "children", "mount", "holders", "small", "multiple"])
def test_occupied_or_ambiguous_instance_storage_is_never_formatted(host, occupied):
    if occupied == "root":
        host.root_device = True
    elif occupied == "children":
        host.disk["children"] = [{"name": "/dev/nvme9n1p1"}]
    elif occupied == "mount":
        host.disk["mountpoints"] = ["/unrelated-data"]
    elif occupied == "holders":
        host.holders = [Path("/synthetic/dm-0")]
    elif occupied == "small":
        host.disk["size"] = swap.BACKING_BYTES - 1
    else:
        host.disks.append(dict(host.disk))
    with pytest.raises(RuntimeError):
        swap.prepare()
    assert host.writes() == []


@pytest.mark.parametrize("probe", ["udevadm", "wipefs", "cmp", "blkid"])
def test_signature_unsigned_data_and_native_probe_failures_are_closed(host, probe):
    if probe == "blkid":
        host.own()
    host.failure = probe
    with pytest.raises(RuntimeError, match=probe):
        swap.prepare()
    assert host.writes() == []


@pytest.mark.parametrize("kind", ["foreign-filesystem", "foreign-swap", "wrong-size", "wrong-page", "multiple-signatures"])
def test_existing_headers_are_not_reformatted(host, kind):
    host.own()
    if kind == "foreign-filesystem":
        host.signatures[str(host.path)][0]["type"] = "ext4"
    elif kind == "foreign-swap":
        host.signatures[str(host.path)][0]["label"] = "someone-else"
    elif kind == "wrong-size":
        host.headers[str(host.path)]["FSSIZE"] = str(swap.USABLE_BYTES - swap.PAGE_BYTES)
    elif kind == "wrong-page":
        host.headers[str(host.path)]["FSBLOCKSIZE"] = str(swap.PAGE_BYTES * 2)
    else:
        host.signatures[str(host.path)].append({"type": "gpt"})
    with pytest.raises(RuntimeError):
        swap.prepare()
    assert host.writes() == []


@pytest.mark.parametrize("config,source", [("/etc/fstab", "/dev/nvme9n1"),
                                           ("/etc/fstab", "LABEL=studio-swap"),
                                           ("/etc/crypttab", "UUID=synthetic-swap-uuid")])
def test_existing_mount_or_encryption_claims_are_preserved(host, config, source):
    host.own()
    host.config[config] = f"{source} none swap defaults 0 0" if config.endswith("fstab") else f"private {source} none"
    with pytest.raises(RuntimeError, match="claimed"):
        swap.prepare()
    assert host.writes() == []


def test_reserved_label_claim_blocks_blank_device_initialization(host):
    host.config["/etc/fstab"] = "LABEL=studio-swap none swap defaults 0 0"
    with pytest.raises(RuntimeError, match="claimed"):
        swap.prepare()
    assert host.writes() == []


@pytest.mark.parametrize("active", [[["/dev/zram0", "1024"]],
                                    [["/dev/nvme9n1", "1024"]],
                                    [["/dev/nvme9n1", "1048576"], ["/dev/zram0", "1024"]]])
def test_foreign_wrong_size_and_duplicate_active_swap_are_untouched(host, active):
    host.swaps = active
    with pytest.raises(RuntimeError):
        swap.prepare()
    assert host.writes() == []


def test_owned_inactive_header_is_activated_without_formatting(host):
    host.own()
    swap.prepare()
    assert host.writes() == [("swapon", str(host.path))]


def test_ebs_only_fallback_is_private_allocated_and_reused(host, monkeypatch):
    host.disks = []
    swap.prepare()
    assert stat.S_IMODE(swap.SWAPFILE.stat().st_mode) == 0o600
    assert swap.SWAPFILE.stat().st_size == swap.BACKING_BYTES
    assert not any(args[0] == "cmp" for args, _ in host.calls)
    previous = host.writes()
    monkeypatch.setattr(os, "statvfs", lambda path: pytest.fail("Reuse/check must not require free space"))
    swap.prepare()
    swap.prepare(check=True)
    assert host.writes() == previous


@pytest.mark.parametrize("kind", ["foreign", "sparse", "mode", "owner", "hardlink", "symlink", "shared-filesystem", "space"])
def test_unsafe_fallback_does_not_overwrite_files_or_allocate(host, kind, tmp_path):
    host.disks = []
    if kind in ("foreign", "sparse", "mode", "owner", "hardlink"):
        host.file(owned=kind != "foreign", sparse=kind == "sparse")
        if kind == "mode":
            swap.SWAPFILE.chmod(0o644)
        elif kind == "owner":
            host.file_uid = 1000
        elif kind == "hardlink":
            os.link(swap.SWAPFILE, tmp_path / "unrelated-file")
    elif kind == "symlink":
        swap.SWAPFILE.parent.mkdir()
        swap.SWAPFILE.symlink_to(tmp_path / "foreign-target")
    elif kind == "shared-filesystem":
        host.fstype = "nfs4"
    else:
        host.free_bytes = swap.BACKING_BYTES + swap.HEADROOM_BYTES - 4096
    with pytest.raises(RuntimeError):
        swap.prepare()
    assert host.writes() == []


def test_failed_new_file_allocation_is_cleaned_up(host):
    host.disks = []
    host.failure = "fallocate"
    with pytest.raises(RuntimeError, match="fallocate"):
        swap.prepare()
    assert not swap.SWAPFILE.exists()
    assert not any(call[0] in ("mkswap", "swapon") for call in host.writes())


def test_check_is_read_only_and_requires_owned_exact_active_swap(host):
    with pytest.raises(RuntimeError, match="not active"):
        swap.prepare(check=True)
    host.own()
    host.swaps = [[str(host.path), str(swap.USABLE_BYTES)]]
    host.disk["mountpoints"] = ["[SWAP]"]
    swap.prepare(check=True)
    assert host.writes() == []
    assert not any(args[0] == "udevadm" for args, _ in host.calls)
    host.headers[str(host.path)]["FSSIZE"] = "4096"
    with pytest.raises(RuntimeError, match="wrong-size"):
        swap.prepare(check=True)
    assert host.writes() == []


def test_native_command_failures_and_timeouts_are_not_treated_as_empty(monkeypatch):
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs:
                        SimpleNamespace(returncode=2, stdout="", stderr="read error"))
    with pytest.raises(RuntimeError, match="read error"):
        swap.run("wipefs", "/synthetic/device")
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired(args[0], kwargs["timeout"])
    monkeypatch.setattr(subprocess, "run", timeout)
    with pytest.raises(subprocess.TimeoutExpired):
        swap.run("cmp", "/synthetic/device", "/dev/zero", timeout=240)
