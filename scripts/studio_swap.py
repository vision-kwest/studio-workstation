#!/usr/bin/env python3
"""Prepare or check one owned 50 GiB swap area on a new Studio desktop."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys

USABLE_BYTES = 50 * 1024**3
PAGE_BYTES = os.sysconf("SC_PAGE_SIZE")
BACKING_BYTES = USABLE_BYTES + PAGE_BYTES
HEADROOM_BYTES = 16 * 1024**3
LABEL = "studio-swap"
SWAPFILE = Path("/var/lib/studio/swapfile")
MODEL = "Amazon EC2 NVMe Instance Storage"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def run(*args, timeout=30):
    result = subprocess.run(args, text=True, capture_output=True, timeout=timeout)
    require(result.returncode == 0, f"{' '.join(args)} failed: {result.stderr.strip()}")
    return result.stdout


def active():
    return [line.split() for line in run("swapon", "--show", "--bytes", "--raw",
                                       "--noheadings", "--output", "NAME,SIZE").splitlines()]


def instance_disk(settle=False):
    if settle:
        run("udevadm", "settle", "--timeout=30")
    disks = json.loads(run("lsblk", "--json", "--bytes", "--paths", "--output",
                           "NAME,TYPE,MODEL,SIZE,MOUNTPOINTS"))["blockdevices"]
    disks = [disk for disk in disks if (disk.get("model") or "").strip() == MODEL]
    require(len(disks) <= 1, "Multiple instance-store disks; refusing ambiguous ownership")
    if not disks:
        return None
    disk = disks[0]
    path = Path(disk["name"])
    info = path.stat()
    require(disk["type"] == "disk" and stat.S_ISBLK(info.st_mode)
            and info.st_rdev != os.stat("/").st_dev and not disk.get("children")
            and all(mount in (None, "[SWAP]") for mount in disk["mountpoints"])
            and int(disk["size"]) >= BACKING_BYTES
            and not any((Path("/sys/class/block") / path.name / "holders").iterdir()),
            f"Refusing root, occupied, or undersized instance-store device: {path}")
    return path


def header(path):
    signatures = json.loads(run("wipefs", "--no-act", "--json", "--output",
                                 "TYPE,LABEL,UUID", str(path)))["signatures"]
    if not signatures:
        return None
    require(len(signatures) == 1 and signatures[0]["type"] == "swap"
            and signatures[0]["label"] == LABEL, f"Refusing foreign signatures: {path}")
    info = dict(line.split("=", 1) for line in
                run("blkid", "--probe", "--output", "export", str(path)).splitlines())
    require(info.get("TYPE") == "swap" and info.get("LABEL") == LABEL
            and info.get("VERSION") == "1" and int(info.get("FSSIZE", 0)) == USABLE_BYTES
            and int(info.get("FSBLOCKSIZE", 0)) == PAGE_BYTES,
            f"Refusing invalid or wrong-size owned swap: {path}")
    return info


def unclaimed(path, info):
    references = {str(path.resolve()), f"LABEL={LABEL}"}
    references.update(f"{key}={info[key]}" for key in ("UUID", "LABEL") if info and key in info)
    for config, column in ((Path("/etc/fstab"), 0), (Path("/etc/crypttab"), 1)):
        if not config.exists():
            continue
        for line in config.read_text().splitlines():
            fields = line.split("#", 1)[0].split()
            if not fields:
                continue
            source = re.sub(r"\\([0-7]{3})", lambda match: chr(int(match[1], 8)), fields[column])
            source = str(Path(source).resolve()) if source.startswith("/") else source
            require(source not in references, f"Refusing device claimed by {config}: {path}")


def file_ready():
    require(SWAPFILE.resolve() == SWAPFILE, "Refusing symlink in swapfile path")
    parent = SWAPFILE.parent
    for directory in parent.parents:
        info = directory.stat()
        require(info.st_uid == 0 and not info.st_mode & 0o022, "Unsafe swapfile ancestor")
    location = parent if parent.exists() else parent.parent
    mount = run("findmnt", "--noheadings", "--output", "TARGET,FSTYPE", "--target", str(location)).split()
    require(len(mount) == 2 and mount[0] == "/" and mount[1] in ("ext4", "xfs"),
            "Swapfile requires the local ext4/xfs root filesystem; never shared storage")
    if parent.exists():
        info = parent.stat()
        require(info.st_uid == 0 and not info.st_mode & 0o022, "Unsafe swapfile directory")
    if SWAPFILE.exists():
        info = SWAPFILE.stat()
        require(stat.S_ISREG(info.st_mode) and info.st_uid == 0 and info.st_nlink == 1
                and stat.S_IMODE(info.st_mode) == 0o600
                and info.st_size == BACKING_BYTES and info.st_blocks * 512 >= BACKING_BYTES,
                "Refusing foreign, incorrectly sized, or sparse swapfile")


def prepare(check=False):
    swaps = active()
    require(len(swaps) <= 1, "Refusing multiple active swap areas")
    require(not check or swaps, "Managed swap is not active")
    path = SWAPFILE if os.path.lexists(SWAPFILE) else instance_disk(settle=not check) or SWAPFILE
    require(not swaps or swaps == [[str(path), str(USABLE_BYTES)]],
            "Refusing foreign or wrong-size active swap; existing swap remains untouched")
    print(f"studio-swap: selected_backing={path} check={check}", flush=True)
    if path == SWAPFILE:
        file_ready()
    exists = path.exists()
    info = header(path) if exists else None
    unclaimed(path, info)
    require(not check or info, "Managed swap header is missing")
    if not info:
        require(not check, "Check cannot initialize swap")
        if path == SWAPFILE:
            require(not exists, "Refusing an existing unowned swapfile")
            space = os.statvfs(path.parent if path.parent.exists() else path.parent.parent)
            require(space.f_bavail * space.f_frsize >= BACKING_BYTES + HEADROOM_BYTES,
                    "Insufficient root space for 50 GiB swap plus 16 GiB free headroom")
            path.parent.mkdir(mode=0o700, exist_ok=True)
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
            os.close(fd)
            try:
                run("fallocate", "--length", str(BACKING_BYTES), str(path), timeout=120)
                run("mkswap", "--label", LABEL, str(path), str(BACKING_BYTES // 1024))
            except Exception:
                path.unlink()
                raise
        else:
            run("cmp", "--silent", "--bytes", str(BACKING_BYTES), str(path), "/dev/zero", timeout=240)
            run("mkswap", "--label", LABEL, str(path), str(BACKING_BYTES // 1024))
        require(header(path), "Swap initialization did not produce the expected header")
    if not swaps:
        run("swapon", str(path))
    require(active() == [[str(path), str(USABLE_BYTES)]], "Managed swap activation/size check failed")
    print(f"studio-swap: backing={path} usable_bytes={USABLE_BYTES} active=true", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Read-only check of managed active swap")
    args = parser.parse_args()
    try:
        if args.check:
            prepare(check=True)
        else:
            with open("/run/studio-swap.lock", "a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                prepare()
    except (RuntimeError, OSError, ValueError, KeyError, IndexError, subprocess.TimeoutExpired) as exc:
        print(f"studio-swap: ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
