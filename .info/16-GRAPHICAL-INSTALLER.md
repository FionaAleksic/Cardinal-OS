# v0.1.5-dev - CARDINAL graphical installer

User screenshot from NL0442 showed the text-mode language selector. The new primary boot entry Install CARDINAL OS (graphical) uses the graphical installer kernel/initrd instead. Mouse and keyboard control, language lists, partition selection, progress and buttons come from the actual GTK frontend.

## Design
- 800x75 native installer header matching rootskel-gtk dimensions. Navy, gold, geometric C symbol, dynamic VERSION. Right side remains empty for live cdebconf step labels.
- Standard Clearlooks GTK 2 theme palette replaces upstream colors; accessible contrast, visible focus, buttons and progress styling. Original separate high-contrast dark theme remains available.
- Live boot artwork from v0.1.3-dev and local console from v0.1.4-dev remain unchanged except version.
- Existing Debian installation logic retained. Some translated text, installer terminology and low-level package provenance may still mention Debian. This is not a custom installer engine.

## Build
live-build trixie: --debian-installer live --debian-installer-gui true. Custom assets in config/includes.installer, which live-build adds to installer initrds. rootskel-gtk 13.0.4 uses /usr/share/graphics/logo_debian.png and logo_debian_dark.png through logo_installer symlinks, and /usr/share/themes/Clearlooks/gtk-2.0/gtkrc. Source references:
- https://manpages.debian.org/trixie/live-build/lb_config.1.en.html
- https://sources.debian.org/src/rootskel-gtk/13.0.4/
- https://live-team.pages.debian.net/live-manual/html/live-manual/customizing-installer.en.html

CI extracts the graphical initrd from the final ISO, compares banner/theme bytes, verifies the bootloader entry and text fallback. installer-banner.png and installer-report.txt are separate release files. Banner image is not a runtime screenshot.

## NL0442 test
Use an isolated test VM with empty virtual disk, two private switches and Secure Boot off. Boot v0.1.5-dev and choose Install CARDINAL OS (graphical). Verify language screen, dark theme, mouse and keyboard, actual version and readable selection. Verify manual disk selection before committing any formatting; choose only the dedicated test VHDX. Choose individual admin credentials, complete installation, eject ISO and reboot from disk. Verify no routing or DHCP is activated by this preview. If GUI fails use text installer in advanced options; report screenshot. Actual GUI layout, installation and persistent system identity are not confirmed by static checks.
## Build #8 failure and correction
GitHub run 47841947705, job 146707738910: live-build completed successfully, ISO 751456 sectors, branding/identity/forwarding checks passed and graphical installer initrd/kernel extracted. The subsequent grep for the primary menu label in grub.cfg failed because trixie live-build sources install_start.cfg and install.cfg separately; the preceding grep matched only a commented example. Fix: extract all three real ISO configuration files, verify active source directives, graphical entry kernel and initrd, text fallback and dark theme using a dedicated parser. Do not waive remaining installer asset checks. Keep version 0.1.5-dev because no release was published for failed build #8; published versions remain immutable. Runtime graphical installer and installation remain untested.
