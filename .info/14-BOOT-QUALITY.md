# v0.1.3-dev boot quality

Prior build used a 480x360 WebP (3546 bytes) scaled to 800x600 for GRUB. NL0442 screenshot shows visible blur; live login otherwise works. New render_boot.py reconstructs navy/gold compass artwork with precise geometry and freshly rendered text at each target size. GRUB uses 1600x1200 PNG (4 times the prior 800x600 pixel count; 11.11 times the 480x360 source). Legacy BIOS uses 640x480, constrained by vesamenu. The existing source remains for reference; no pixel-identical reproduction claimed.

GRUB graphics mode list prefers 1600x1200, with 1024x768, 800x600, 640x480 and auto as fallbacks. See https://www.gnu.org/software/grub/manual/grub/html_node/Simple-configuration.html and https://live-team.pages.debian.net/live-manual/html/live-manual/customizing-binary.en.html. Hyper-V firmware and VM window scaling may limit visible resolution. The bootloader menu remains interactive; no actions are painted into the image.

Tests: local renderer and unit tests, ISO-embedded PNG resolution and identity checks, subsequent actual Hyper-V reboot (pending). No change to existing VM or networking. Upstream installer remains unchanged.

The prerelease includes boot-preview.png extracted from the final ISO for independent review before downloading the ISO.
