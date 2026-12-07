# Branding preview v0.1.0-dev.2

The v0.1.0-dev.1 screenshot from NL0442 confirms successful live automatic login. The new approved branding is dark navy and gold with the geometric C/compass emblem, wordmark CARDINALOS, and slogan Control. Protect. Maintain. The generated boot menu artwork is integrated as a compact WebP derivative; full quality source and further design assets are separate.

Build: prepare_branding.py converts approved artwork into bootloader-compatible PNGs and inserts the version dynamically. Upstream GRUB and ISOLINUX templates retain functional live, failsafe, installer and utilities entries. Normal live hostname is cardinals. OS-facing identity and MOTD show Cardinals OS. Debian package repositories, kernel provenance, component licenses and low-level diagnostics are intentionally not renamed. The textual Debian Installer itself is still upstream (menu label customized); installed-system boot visuals and graphical initramfs splash require further implementation/testing.

CI checks boot images against actual ISO contents, live filesystem identity/version and user-setup package. No production networking changes. The new ISO must be boot-tested on NL0442; installation not yet validated. Documentation only is not proof of a successful build.
