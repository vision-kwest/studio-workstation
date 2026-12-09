#!/bin/bash
# Native Ubuntu runner acceptance. Simulate only the DCV session lookup.
set -eu -o pipefail
dir=$(mktemp -d)
owner=studio-sudo-test
useradd -u 2000 -G video -m "$owner"
trap 'userdel -r "$owner"; rm -rf "$dir"' EXIT
password=$(openssl rand -hex 24)
printf '%s:%s\n' "$owner" "$password" | chpasswd
cat > "$dir/dcv" <<'SH'
#!/bin/sh
test "$*" = 'describe-session console --json' || exit 1
printf '{"owner":"%s"}\n' "$CONSOLE_OWNER"
SH
chmod 755 "$dir/dcv"
export PATH="$dir:$PATH"

if CONSOLE_OWNER=root sh scripts/repair_desktop_sudo.sh; then exit 1; fi
if sudo -n -l -U "$owner" -- /usr/bin/apt-get install gimp; then exit 1; fi
export CONSOLE_OWNER="$owner"
sh scripts/repair_desktop_sudo.sh
sh scripts/repair_desktop_sudo.sh
id -nG "$owner" | tr ' ' '\n' | grep -Fxq video
if runuser -u "$owner" -- sudo -k -n id -u; then exit 1; fi
if printf 'wrong\n' | runuser -u "$owner" -- sudo -k -S -p '' id -u; then exit 1; fi
test "$(printf '%s\n' "$password" | runuser -u "$owner" -- sudo -k -S -p '' id -u)" = 0
printf '%s\n' "$password" | runuser -u "$owner" -- sudo -k -S -p '' apt-get --simulate install gimp >/dev/null
