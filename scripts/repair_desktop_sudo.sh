#!/bin/sh
# Run as root on a named Studio CPU/GPU desktop.
set -eu
owner=$(getent -s files passwd 2000 | cut -d: -f1)
test -n "$owner" || { echo "Missing local desktop UID 2000" >&2; exit 1; }
console_owner=$(dcv describe-session console --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["owner"])')
test "$owner" = "$console_owner" || { echo "DCV owner differs from local desktop owner" >&2; exit 1; }

if ! id -nG "$owner" | tr ' ' '\n' | grep -Fxq sudo; then
    usermod -aG sudo -- "$owner"
fi
# Check the effective root policy without running a package transaction.
sudo -n -l -U "$owner" -u root -- /usr/bin/apt-get install >/dev/null
