#!/usr/bin/env bash
set -euo pipefail
export LC_ALL=C
repo="$(cd "$(dirname "$0")/../.." && pwd)"
out="$repo/build/output"
if [[ $EUID -ne 0 || "$(uname -m)" != x86_64 ]]; then
  echo 'Run as root in an isolated Debian 13 amd64 build environment.' >&2; exit 1
fi
. /etc/os-release
[[ "$ID" == debian && "$VERSION_ID" == 13 ]] || { echo 'Debian 13 required' >&2; exit 1; }
for cmd in lb debootstrap xorriso sha256sum; do command -v "$cmd" >/dev/null; done
mkdir -p "$out" "$repo/build/cache"
work="$(mktemp -d "$repo/build/cache/iso.XXXXXXXX")"
echo "Build workspace: $work"
cd "$work"
lb config --mode debian --distribution trixie --architecture amd64 \
  --binary-image iso-hybrid --bootloaders "syslinux grub-efi" \
  --debian-installer live --debian-installer-gui false \
  --archive-areas "main contrib non-free-firmware" \
  --iso-application "CARDINAL OS" --iso-volume "CARDINAL_OS_DEV" \
  --image-name cardinal --checksums sha256 --apt-recommends false
cp -a "$repo/build/iso-builder/config/." config/
install -Dm755 "$repo/networking/cardinal_network.py" config/includes.chroot/usr/local/bin/cardinal-network
install -Dm644 "$repo/VERSION" config/includes.chroot/etc/cardinal/version
chmod +x config/hooks/live/*.hook.chroot
lb build 2>&1 | tee "$out/build.log"
shopt -s nullglob
images=(*.iso)
[[ ${#images[@]} -eq 1 ]] || { echo 'Expected exactly one ISO' >&2; exit 1; }
name="CARDINAL-OS-v$(tr -d '\r\n' < "$repo/VERSION")-amd64.iso"
install -m644 "${images[0]}" "$out/$name"
(cd "$out" && sha256sum "$name" > SHA256SUMS)
xorriso -indev "$out/$name" -report_el_torito plain > "$out/boot-report.txt" 2>&1
for manifest in *.packages; do cp "$manifest" "$out/"; done
echo "ISO generated at $out/$name; boot and install tests still required."
