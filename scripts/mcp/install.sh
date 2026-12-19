#!/bin/bash
# Install optional app control once on shared storage; run as the desktop user.
set -euo pipefail
source_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
unity_project=
trellis=/studio/bin/TRELLIS
[[ -f $trellis && -x $trellis ]] || trellis=
if [[ $# == 1 && $1 == --trellis-only ]]; then
  [[ -n $trellis ]] || { echo 'Install the TRELLIS Studio launcher first.' >&2; exit 1; }
elif (( $# )); then
  if [[ $# != 2 || $1 != --unity-project ]]; then
    echo 'Usage: bash scripts/mcp/install.sh [--unity-project PATH | --trellis-only]' >&2
    exit 2
  fi
  unity_project=$2
fi
[[ $(id -u) != 0 && -w /studio/apps ]] || {
  echo 'Run as the desktop user with writable /studio mounted.' >&2; exit 1;
}
opencode=/studio/apps/opencode/current/opencode
[[ -x $opencode ]] || { echo 'Install the shared OpenCode application first.' >&2; exit 1; }
base=/studio/apps/mcp
mkdir -p "$base" /studio/bin /studio/apps/opencode/config
exec 9>"$base/.install.lock"
flock -n 9 || { echo 'Another MCP installation is running.' >&2; exit 1; }
stamp=$(date -u +%Y%m%dT%H%M%S.%N)
backup() {
  if [[ -e $1 ]]; then cp -pL -- "$1" "$1.before-studio-mcp.$stamp"; fi
}
configs=(/studio/apps/opencode/config)
local_config=${OPENCODE_CONFIG_DIR:-${XDG_CONFIG_HOME:-$HOME/.config}/opencode}
if [[ -n ${OPENCODE_CONFIG_DIR:-} || -e $local_config/opencode.json ||
      -L $local_config/opencode.json || -e $local_config/opencode.jsonc ||
      -L $local_config/opencode.jsonc || -e $local_config/.opencode/opencode.json ||
      -e $local_config/.opencode/opencode.jsonc ]]; then
  configs+=("$local_config")
fi
for config in "${configs[@]}"; do
  count=0
  for file in "$config"/opencode.json{,c} "$config"/.opencode/opencode.json{,c}; do
    [[ ! -L $file || -e $file ]] || { echo "Broken config link: $file" >&2; exit 1; }
    if [[ -e $file ]]; then count=$((count + 1)); fi
  done
  [[ $count -le 1 ]] || { echo "Resolve competing OpenCode configs in $config first." >&2; exit 1; }
  if [[ $config == /studio/apps/opencode/config &&
        ( -e $config/.opencode/opencode.json || -e $config/.opencode/opencode.jsonc ) ]]; then
    echo "Preserved nested shared OpenCode config in $config/.opencode; use a root opencode.json or opencode.jsonc." >&2
    exit 1
  fi
done
for config in "${configs[@]}"; do
  for file in "$config"/opencode.json{,c} "$config"/.opencode/opencode.json{,c}; do
    backup "$file"
  done
done
if [[ ! -e /studio/apps/opencode/config/opencode.json &&
      ! -e /studio/apps/opencode/config/opencode.jsonc ]]; then
  cp "$source_dir/../studio-shell/opencode.json" /studio/apps/opencode/config/opencode.json
fi
backup /studio/bin/OPENCODE
install -m 755 "$source_dir/../studio-shell/OPENCODE" /studio/bin/OPENCODE

install_environment() {
  local name=$1 version=$2 target="$base/$1/$2"
  [[ ! -e $base/$name/current || -L $base/$name/current ]] || {
    echo "Preserved unexpected directory: $base/$name/current" >&2; exit 1;
  }
  if [[ -f $target/requirements.txt ]] && cmp -s "$source_dir/$name-requirements.txt" "$target/requirements.txt"; then
    "$target/venv/bin/python" -m pip check
  else
    [[ $(readlink -f "$base/$name/current") != "$target" ]] || {
      echo "Preserved active environment with a different or incomplete lock: $target" >&2; exit 1;
    }
    python3 -m venv "$target/venv"
    "$target/venv/bin/python" -m pip install --disable-pip-version-check -r "$source_dir/$name-requirements.txt"
    "$target/venv/bin/python" -m pip check
    if [[ $name == blender ]]; then
      "$target/venv/bin/python" -c 'from blender_mcp.addon_manager import get_bundled_addon_path; import shutil,sys; shutil.copyfile(get_bundled_addon_path(),sys.argv[1])' "$target/addon.py"
    fi
    cp "$source_dir/$name-requirements.txt" "$target/requirements.txt"
  fi
  # Never expose an incomplete environment. Keep older versions for rollback.
  ln -s "$version" "$base/$name/.current.$stamp"
  mv -Tf "$base/$name/.current.$stamp" "$base/$name/current"
}
register() {
  local config name=$1
  shift
  for config in "${configs[@]}"; do
    OPENCODE_CONFIG_DIR="$config" "$opencode" mcp add "$name" --global "$@"
  done
}

if [[ -n $trellis ]]; then
  register studio-trellis -- "$trellis" mcp
  if [[ ${1:-} == --trellis-only ]]; then
    echo 'TRELLIS registered. Start TRELLIS, then use OPENCODE mcp list.'
    exit 0
  fi
else
  echo 'Skipping TRELLIS Studio: launcher is absent or not executable.'
fi
if [[ -x /studio/apps/blender/current/blender ]]; then
  install_environment blender 2.4.0
  backup "$base/blender/blender-prepare.py"
  install -m 644 "$source_dir/blender-prepare.py" "$base/blender/blender-prepare.py"
  backup /studio/bin/BLENDER
  install -m 755 "$source_dir/../studio-shell/BLENDER" /studio/bin/BLENDER
  register studio-blender --env BLENDER_HOST=127.0.0.1 --env BLENDER_PORT=9876 \
    --env DISABLE_TELEMETRY=true -- "$base/blender/current/venv/bin/mcp-for-blender"
else
  echo 'Skipping Blender: shared application is absent.'
fi
if [[ -x /studio/apps/comfy-desktop/current/Comfy-Desktop.AppImage ]]; then
  install_environment comfy 0.11.0
  backup "$base/comfy/comfy-mcp"
  install -m 755 "$source_dir/comfy-mcp" "$base/comfy/comfy-mcp"
  register studio-comfy --env COMFY_NO_TELEMETRY=1 -- "$base/comfy/comfy-mcp"
else
  echo 'Skipping Comfy: shared Desktop application is absent.'
fi
if [[ -n $unity_project ]]; then
  python3 "$source_dir/setup-unity.py" "$unity_project"
fi
echo 'MCP setup finished. Launch the desired app, then use OPENCODE mcp list.'
