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
for cmd in lb debootstrap xorriso sha256sum python3 unsquashfs cpio gzip; do command -v "$cmd" >/dev/null; done
mkdir -p "$out" "$repo/build/cache"
work="$(mktemp -d "$repo/build/cache/iso.XXXXXXXX")"
echo "Build workspace: $work"
cd "$work"
lb config --mode debian --distribution trixie --architecture amd64 \
  --binary-image iso-hybrid --bootloaders "syslinux grub-efi" \
  --debian-installer live --debian-installer-gui true \
  --archive-areas "main contrib non-free-firmware" \
  --iso-application "CARDINAL OS" --iso-volume "CARDINAL_OS_DEV" \
  --bootappend-live "boot=live components hostname=cardinal quiet" --image-name cardinal --checksums sha256 --apt-recommends false
cp -a "$repo/build/iso-builder/config/." config/
if [[ "$(tr -d '\r\n' < "$repo/PROFILE")" == bastion-f200 ]]; then
  printf '%s\n' conntrack > config/package-lists/cardinal-bastion-session.list.chroot
fi
python3 "$repo/build/iso-builder/prepare_branding.py" "$repo" "$work/config"
python3 "$repo/branding/render_installer.py" --prepare "$work/config"
install -Dm755 "$repo/networking/cardinal_network.py" config/includes.chroot/usr/local/bin/cardinal-network
install -Dm755 "$repo/networking/cardinal_interface.py" config/includes.chroot/usr/local/bin/cardinal-interface
install -Dm644 "$repo/networking/cardinal_dhcp.py" config/includes.chroot/usr/local/lib/cardinal/cardinal_dhcp.py
for component in cardinal_routing cardinal_firewall cardinal_nat cardinal_dns cardinal_bridge cardinal_sessions; do
  if [[ -f "$repo/networking/$component.py" ]]; then
    install -Dm644 "$repo/networking/$component.py" "config/includes.chroot/usr/local/lib/cardinal/$component.py"
  fi
done
install -Dm644 "$repo/networking/cardinal_network.py" config/includes.chroot/usr/local/lib/cardinal/cardinal_network.py
install -Dm755 "$repo/cli/cardinal_console.py" config/includes.chroot/usr/local/bin/cardinal-console
install -Dm755 "$repo/management/cardinal_management.py" config/includes.chroot/usr/local/bin/cardinal-management
install -Dm644 "$repo/management/cardinal_management.py" config/includes.chroot/usr/local/lib/cardinal/cardinal_management.py
install -Dm755 "$repo/management/cardinal_ssh.py" config/includes.chroot/usr/local/bin/cardinal-ssh
install -Dm755 "$repo/management/cardinal_update.py" config/includes.chroot/usr/local/bin/cardinal-update
install -Dm644 "$repo/management/cardinal_update.py" config/includes.chroot/usr/local/lib/cardinal/cardinal_update.py
install -Dm755 "$repo/management/cardinal_update_worker.py" config/includes.chroot/usr/local/bin/cardinal-update-worker
install -Dm644 "$repo/updates/public.pem" config/includes.chroot/usr/share/cardinal/update-public.pem
for asset in cardinal_auth.py cardinal_login.py; do
  install -Dm644 "$repo/management/$asset" "config/includes.chroot/usr/local/lib/cardinal/$asset"
done
install -Dm755 "$repo/management/cardinal_provision.py" config/includes.chroot/usr/local/bin/cardinal-provision
install -Dm644 "$repo/management/cardinal_provision.py" config/includes.chroot/usr/local/lib/cardinal/cardinal_provision.py
chmod 755 config/includes.installer/usr/lib/finish-install.d/85-cardinal-management
install -Dm755 "$repo/management/cardinal_status_banner.py" config/includes.chroot/usr/local/bin/cardinal-status-banner
chmod 644 config/includes.chroot/etc/profile.d/90-cardinal-console.sh
install -Dm644 "$repo/VERSION" config/includes.chroot/etc/cardinal/version
install -Dm644 "$repo/PROFILE" config/includes.chroot/etc/cardinal/profile
if [[ "$(tr -d '\r\n' < "$repo/PROFILE")" == bastion-f200 ]]; then
  for asset in profile.json navigation.json style.css web.py; do
    install -Dm644 "$repo/profiles/bastion-f200/$asset" "config/includes.chroot/usr/share/cardinal/profiles/bastion-f200/$asset"
  done
fi
chmod +x config/hooks/live/*.hook.chroot config/hooks/live/*.hook.binary
lb build 2>&1 | tee "$out/build.log"
shopt -s nullglob
images=(*.iso)
[[ ${#images[@]} -eq 1 ]] || { echo 'Expected exactly one ISO' >&2; exit 1; }
identity="$(python3 "$repo/build/iso-builder/release_identity.py" "$repo")"
tag="$(printf '%s\n' "$identity" | head -n1)"
name="$(printf '%s\n' "$identity" | tail -n1)"
printf '%s\n' "$tag" > "$out/RELEASE_TAG"
printf '%s\n' "$name" > "$out/ISO_NAME"
install -m644 "${images[0]}" "$out/$name"
(cd "$out" && sha256sum "$name" > SHA256SUMS)
xorriso -indev "$out/$name" -report_el_torito plain > "$out/boot-report.txt" 2>&1
for manifest in *.packages; do cp "$manifest" "$out/"; done
if [[ "$(tr -d '\r\n' < "$repo/PROFILE")" == bastion-f200 ]]; then
  grep -Eq '^conntrack[[:space:]]' ./*.packages
fi
mkdir -p "$work/verify"
for path in boot/grub isolinux; do
  xorriso -osirrox on -indev "$out/$name" -extract "/$path/splash.png" "$work/verify/$(basename "$path").png"
done
cmp "$work/verify/grub.png" config/bootloaders/grub-pc/splash.png
cmp "$work/verify/isolinux.png" config/bootloaders/syslinux_common/splash.png
squash="$work/binary/live/filesystem.squashfs"
unsquashfs -cat "$squash" etc/os-release | grep -Fx "ID=cardinal"
[[ "$(unsquashfs -cat "$squash" etc/hostname)" == "cardinal" ]]
unsquashfs -cat "$squash" etc/live/config.conf.d/10-cardinal.conf | grep -Fx "LIVE_HOSTNAME=cardinal"
python3 - "$work/verify/grub.png" "$work/verify/isolinux.png" <<'PYIMAGE'
import sys
from PIL import Image
for path, size in zip(sys.argv[1:], [(1600,1200),(640,480)]):
    with Image.open(path) as im:
        if im.size != size or im.mode != "RGB":
            raise SystemExit(f"Unexpected boot image {path}: {im.size} {im.mode}")
        im.verify()
    print(f"Boot image verified: {path} {size}")
PYIMAGE
grep -Eq '(^|[[:space:]])hostname=cardinal([[:space:]]|$)' binary/boot/grub/grub.cfg
if grep -R -n -E 'hostname=cardinals([[:space:]]|$)' binary/boot/grub --include='*.cfg'; then
    echo 'Stale hostname in boot configuration' >&2; exit 1
fi
version="$(tr -d '\r\n' < "$repo/VERSION")"
[[ "$(unsquashfs -cat "$squash" etc/cardinal/version)" == "$version" ]]
unsquashfs -cat "$squash" etc/issue | grep -F "v$version"
unsquashfs -cat "$squash" etc/issue | grep -F 'Run cardinal-console'
for pair in   "usr/local/bin/cardinal-console:cli/cardinal_console.py"   "usr/local/lib/cardinal/cardinal_network.py:networking/cardinal_network.py"   "etc/profile.d/90-cardinal-console.sh:build/iso-builder/config/includes.chroot/etc/profile.d/90-cardinal-console.sh"; do
  unsquashfs -cat "$squash" "${pair%%:*}" | cmp - "$repo/${pair#*:}"
done
mkdir -p "$work/verify/console"
unsquashfs -cat "$squash" usr/local/bin/cardinal-console > "$work/verify/console/cardinal-console.py"
unsquashfs -cat "$squash" usr/local/lib/cardinal/cardinal_network.py > "$work/verify/console/cardinal_network.py"
python3 -m py_compile "$work/verify/console/cardinal-console.py" "$work/verify/console/cardinal_network.py"
# Ensure the draft-only preview retains the existing no-forwarding and masked service defaults.
unsquashfs -cat "$squash" etc/sysctl.d/90-cardinal-safe.conf | grep -Fx 'net.ipv4.ip_forward = 0'
unsquashfs -cat "$squash" etc/sysctl.d/90-cardinal-safe.conf | grep -Fx 'net.ipv6.conf.all.forwarding = 0'
# Verify the real graphical installer contained in the final ISO (not the live filesystem).
xorriso -osirrox on -indev "$out/$name" -extract /install/gtk/initrd.gz "$work/verify/gtk-initrd.gz"
xorriso -osirrox on -indev "$out/$name" -extract /install/gtk/vmlinuz "$work/verify/gtk-vmlinuz"
for cfg in grub.cfg install_start.cfg install.cfg; do
  xorriso -osirrox on -indev "$out/$name" -extract "/boot/grub/$cfg" "$work/verify/$cfg"
done
test -s "$work/verify/gtk-vmlinuz"
python3 "$repo/build/iso-builder/verify_installer_menu.py" "$work/verify"
mkdir -p "$work/verify/gtk"
(
  cd "$work/verify/gtk"
  gzip -dc ../gtk-initrd.gz | cpio -id --quiet --no-absolute-filenames
)
for asset in usr/share/graphics/logo_debian.png usr/share/graphics/logo_debian_dark.png usr/share/graphics/logo_debian.ini usr/share/themes/Clearlooks/gtk-2.0/gtkrc preseed.cfg usr/lib/finish-install.d/85-cardinal-management usr/share/cardinal/management.templates; do
  cmp "$work/verify/gtk/$asset" "$work/config/includes.installer/$asset"
done
test -s "$work/verify/gtk/usr/share/graphics/logo_installer.png"
test -x "$work/verify/gtk/usr/lib/finish-install.d/85-cardinal-management"
sh -n "$work/verify/gtk/usr/lib/finish-install.d/85-cardinal-management"
test -s "$work/verify/gtk/usr/share/themes/dark/gtk-2.0/gtkrc"
cp "$work/verify/gtk/usr/share/graphics/logo_debian.png" "$out/installer-banner.png"
printf '%s\n' "Graphical installer kernel/initrd present; CARDINAL banner and GTK theme verified; text fallback and accessibility theme present." > "$out/installer-report.txt"
# Verify new installed-system assets and services are in the live-installer payload.
unsquashfs -cat "$squash" usr/local/bin/cardinal-management | cmp - "$repo/management/cardinal_management.py"
for asset in cardinal_auth.py cardinal_login.py; do
  unsquashfs -cat "$squash" "usr/local/lib/cardinal/$asset" | cmp - "$repo/management/$asset"
done
unsquashfs -cat "$squash" usr/lib/sysusers.d/cardinal-web.conf | cmp - config/includes.chroot/usr/lib/sysusers.d/cardinal-web.conf
unsquashfs -cat "$squash" usr/local/bin/cardinal-status-banner | cmp - "$repo/management/cardinal_status_banner.py"
unsquashfs -cat "$squash" usr/share/grub/themes/cardinal/theme.txt | cmp - "$repo/branding/installed-grub-theme.txt"
unsquashfs -cat "$squash" usr/local/bin/cardinal-provision | cmp - "$repo/management/cardinal_provision.py"
unsquashfs -cat "$squash" usr/local/lib/cardinal/cardinal_provision.py | cmp - "$repo/management/cardinal_provision.py"
unsquashfs -cat "$squash" usr/local/bin/cardinal-ssh | cmp - "$repo/management/cardinal_ssh.py"
unsquashfs -cat "$squash" usr/local/lib/cardinal/cardinal_management.py | cmp - "$repo/management/cardinal_management.py"
unsquashfs -cat "$squash" usr/local/bin/cardinal-update | cmp - "$repo/management/cardinal_update.py"
unsquashfs -cat "$squash" usr/local/lib/cardinal/cardinal_update.py | cmp - "$repo/management/cardinal_update.py"
unsquashfs -cat "$squash" usr/local/bin/cardinal-update-worker | cmp - "$repo/management/cardinal_update_worker.py"
unsquashfs -cat "$squash" usr/share/cardinal/update-public.pem | cmp - "$repo/updates/public.pem"
unsquashfs -cat "$squash" usr/local/bin/cardinal-interface | cmp - "$repo/networking/cardinal_interface.py"
unsquashfs -cat "$squash" usr/local/lib/cardinal/cardinal_dhcp.py | cmp - "$repo/networking/cardinal_dhcp.py"
for component in cardinal_routing cardinal_firewall cardinal_nat cardinal_dns cardinal_bridge cardinal_sessions; do
  if [[ -f "$repo/networking/$component.py" ]]; then
    unsquashfs -cat "$squash" "usr/local/lib/cardinal/$component.py" | cmp - "$repo/networking/$component.py"
  fi
done
for rel in etc/systemd/system/cardinal-interface.service etc/systemd/system/cardinal-update.service etc/systemd/system/cardinal-update-recovery.service etc/cardinal/sshd_config etc/systemd/system/cardinal-ssh.service etc/systemd/system/cardinal-network-bootstrap.service etc/default/grub.d/91-cardinal-theme.cfg etc/systemd/system/cardinal-web.service etc/systemd/system/cardinal-banner.service etc/systemd/system/cardinal-banner.timer etc/profile.d/91-cardinal-status.sh; do
  unsquashfs -cat "$squash" "$rel" | cmp - "config/includes.chroot/$rel"
done
unsquashfs -cat "$squash" usr/share/grub/themes/cardinal/background.png | cmp - "$work/verify/grub.png"
unsquashfs -ll "$squash" > "$work/verify/squash-files.txt"
if [[ "$(tr -d '\r\n' < "$repo/PROFILE")" == bastion-f200 ]]; then
  grep -E 'squashfs-root/usr/sbin/conntrack$' "$work/verify/squash-files.txt"
fi
grep -F 'etc/systemd/system/kea-dhcp4-server.service -> /dev/null' "$work/verify/squash-files.txt"
grep -F 'etc/systemd/system/multi-user.target.wants/cardinal-network-bootstrap.service ->' "$work/verify/squash-files.txt"
grep -F 'etc/systemd/system/multi-user.target.wants/cardinal-interface.service ->' "$work/verify/squash-files.txt"
grep -F 'etc/systemd/system/multi-user.target.wants/cardinal-update.service ->' "$work/verify/squash-files.txt"
grep -F 'etc/systemd/system/multi-user.target.wants/cardinal-update-recovery.service ->' "$work/verify/squash-files.txt"
grep -F 'etc/systemd/system/multi-user.target.wants/cardinal-ssh.service ->' "$work/verify/squash-files.txt"
grep -F 'etc/systemd/system/ssh.service -> /dev/null' "$work/verify/squash-files.txt"
grep -F 'etc/systemd/system/ssh.socket -> /dev/null' "$work/verify/squash-files.txt"
if grep -Eq 'squashfs-root/etc/ssh/ssh_host_.*_key([[:space:]]|$)' "$work/verify/squash-files.txt"; then
  echo 'Unexpected bundled SSH host key' >&2; exit 1
fi
grep -F 'etc/systemd/system/multi-user.target.wants/cardinal-web.service ->' "$work/verify/squash-files.txt"
grep -F 'etc/systemd/system/timers.target.wants/cardinal-banner.timer ->' "$work/verify/squash-files.txt"
grep -F 'etc/issue.d/90-cardinal.issue -> /run/cardinal-console/status.issue' "$work/verify/squash-files.txt"
if grep -Eq 'squashfs-root/etc/cardinal/management-interface([[:space:]]|$)' "$work/verify/squash-files.txt"; then
  echo 'Unexpected preconfigured management interface' >&2; exit 1
fi
printf '%s\n' 'Installed GRUB, console, DHCP, HTTPS authentication modules and live/installed management assets verified; runtime setup and connectivity require retest.' > "$out/management-report.txt"
[[ "$(unsquashfs -cat "$squash" etc/cardinal/profile)" == "$(tr -d '\r\n' < "$repo/PROFILE")" ]]
if [[ "$(tr -d '\r\n' < "$repo/PROFILE")" == bastion-f200 ]]; then
  for asset in profile.json navigation.json style.css web.py; do
    unsquashfs -cat "$squash" "usr/share/cardinal/profiles/bastion-f200/$asset" | cmp - "$repo/profiles/bastion-f200/$asset"
  done
fi
if grep -F 'squashfs-root/etc/cardinal/web-auth/' "$work/verify/squash-files.txt"; then
  echo 'Unexpected bundled web credentials' >&2; exit 1
fi
cp "$repo/PROFILE" "$out/PROFILE"
cp "$repo/VERSION" "$out/VERSION"
cp "$work/verify/grub.png" "$out/boot-preview.png"
echo "ISO generated at $out/$name; branding and identity verified; boot and install tests still required."
