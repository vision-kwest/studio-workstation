#!/bin/bash
# Install as the workstation user. Leave RES, system Python and the driver alone.
set -euo pipefail
revision=a77d36153206d176a4540a1746c7c87e1a93d11e
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
base="$HOME/.local/share/trellis-studio"
root="$base/$revision"
models=/studio/models/trellis/$revision

case "$*" in
  ''|--workshop-only|--accept-dinov3-license) ;;
  *) echo "Usage: $0 [--workshop-only | --accept-dinov3-license]" >&2; exit 2 ;;
esac
[[ $(id -u) != 0 && -w /studio/apps && -w /studio/bin ]] || {
  echo 'Run as the desktop user with writable /studio mounted.' >&2; exit 1;
}
mkdir -p "$base" "$models"/{models,unirig}
exec 9>"$models/.install.lock"
flock -n 9 || { echo 'Another TRELLIS installation is running.' >&2; exit 1; }
[[ -L $base/current || ! -e $base/current ]] || exit 1
if [[ ! -d $root ]]; then
  tmp=$(mktemp -d "$base/source.XXXXXXXX")
  trap 'rm -rf "$tmp"' EXIT
  git init -q "$tmp"
  git -C "$tmp" fetch --depth=1 https://github.com/yoslo59/TRELLIS-Studio.git "$revision"
  git -C "$tmp" checkout -q --detach "$revision"
  mv -T "$tmp" "$root"
  trap - EXIT
fi
cd "$root"
[[ $(git rev-parse HEAD) == "$revision" ]] && git diff --quiet HEAD -- || {
  echo 'Preserved a modified TRELLIS checkout.' >&2; exit 1;
}
link_models() {
  if [[ ! -e $2 && ! -L $2 ]]; then ln -sT "$1" "$2"; fi
  [[ -L $2 && $1 -ef $2 ]] || { echo "Preserved conflicting path: $2" >&2; exit 1; }
}
link_models "$models/models" models
link_models "$models/unirig" UniRig/models
export PATH="$base/node/bin:$PATH"
export TRELLIS_BLENDER="${TRELLIS_BLENDER:-$base/blender/blender}"
export CUDA_HOME="${CUDA_HOME:-$base/cuda}"
export MAX_JOBS=${MAX_JOBS:-2}
if [[ ${1:-} != --workshop-only ]]; then
  [[ -x $TRELLIS_BLENDER && -x $CUDA_HOME/bin/nvcc ]] || {
    echo 'Install Blender 5.2 and CUDA 12.8 first. See docs/installation/trellis-studio.md.' >&2
    exit 1
  }
fi
# A completed GPU build can leave less free space than upstream's fresh-build minimum.
if [[ -f .studio-gpu-verified ]]; then
  bash install-studio.sh --verify-only
else
  bash install-studio.sh --no-launch "$@"
  if [[ ${1:-} != --workshop-only ]]; then touch .studio-gpu-verified; fi
fi
ln -sT "$revision" "$base/.current.$$"
mv -Tf "$base/.current.$$" "$base/current"
install -m755 "$here/../studio-shell/TRELLIS" /studio/bin/.TRELLIS.$$
mv -Tf /studio/bin/.TRELLIS.$$ /studio/bin/TRELLIS
echo 'Ready. Run TRELLIS and register OpenCode with bash scripts/mcp/install.sh --trellis-only.'
