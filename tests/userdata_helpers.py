"""Inspect packaged guest commands without executing workstation setup."""
import base64
import gzip
import re


def standalone_commands(data):
    match = re.search(r"printf '%s' '([A-Za-z0-9+/=]+)' \| base64 --decode \| gzip --decompress > /root/bootstrap/studio-standalone-setup.sh", data)
    assert match, "Missing compressed standalone command"
    return gzip.decompress(base64.b64decode(match[1], validate=True)).decode()


def guest_script(commands, destination):
    match = re.search(r"cat > " + re.escape(destination) + r" <<'STUDIO_GUEST_SCRIPT'\n(.*?)^STUDIO_GUEST_SCRIPT$", commands, re.S | re.M)
    assert match, destination
    return match[1]
