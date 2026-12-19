#!/bin/bash
# Private Linux toolchain for the Studio build. Do not upgrade the host driver or Blender.
set -euo pipefail
base="$HOME/.local/share/trellis-studio"
cache=/studio/apps/trellis-studio/deps
[[ $(id -u) != 0 && -w /studio/apps ]] || exit 1
mkdir -p "$cache" "$base"
exec 9>"$cache/.lock"
flock -n 9 || { echo 'Another prerequisite install is running.' >&2; exit 1; }
while read -r digest archive; do
  case "$archive" in
    node-*) dir=node; url=https://nodejs.org/dist/v22.24.0 ;;
    blender-*) dir=blender; url=https://mirrors.dotsrc.org/blender/release/Blender5.2 ;;
    cuda_*) dir=cuda; url="https://developer.download.nvidia.com/compute/cuda/redist/${archive%%-linux*}/linux-x86_64" ;;
    *) exit 1 ;;
  esac
  file=$cache/$archive
  if [[ ! -e $file ]]; then
    curl -fsSL --retry 3 "$url/$archive" -o "$file.part"
    echo "$digest  $file.part" | sha256sum -c -
    mv -T "$file.part" "$file"
  fi
  echo "$digest  $file" | sha256sum -c -
  mkdir -p "$base/$dir"
  tar -xJf "$file" --strip-components=1 -C "$base/$dir"
done < "$(dirname "$0")/SHA256SUMS"
"$base/node/bin/node" --version
"$base/cuda/bin/nvcc" --version
"$base/blender/blender" --version
