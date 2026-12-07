#!/usr/bin/env python3
"""Check the real generated GRUB installer entries, not commented examples."""
import re
import sys
from pathlib import Path

def active(text):
    return "\n".join(line for line in text.splitlines()
                     if line.strip() and not line.lstrip().startswith("#"))

def verify(directory):
    main, start, advanced = (active((directory / name).read_text(encoding="utf-8"))
                             for name in ("grub.cfg", "install_start.cfg", "install.cfg"))
    for name in ("install_start.cfg", "install.cfg"):
        if not re.search(r"(?m)^\s*source\s+/boot/grub/" + re.escape(name) + r"\s*$", main):
            raise ValueError(f"Main GRUB configuration does not source {name}")
    entry = re.search(r"""(?m)^\s*menuentry\s+['"]Install CARDINAL OS \(graphical\)['"][^{]*\{([^}]+)\}""", start)
    if entry is None:
        raise ValueError("Primary CARDINAL graphical installer entry missing")
    if not re.search(r"(?m)^\s*linux\s+/install/gtk/vmlinuz(?:\s|$)", entry.group(1)):
        raise ValueError("Primary graphical entry has wrong kernel")
    if not re.search(r"(?m)^\s*initrd\s+/install/gtk/initrd\.gz(?:\s|$)", entry.group(1)):
        raise ValueError("Primary graphical entry has wrong initrd")
    for path in ("/install/vmlinuz", "/install/initrd.gz"):
        command = "linux" if path.endswith("vmlinuz") else "initrd"
        if not re.search(r"(?m)^\s*" + command + r"\s+" + re.escape(path) + r"(?:\s|$)", advanced):
            raise ValueError(f"Text installer fallback missing: {path}")
    if not re.search(r"(?m)^\s*linux\s+/install/gtk/vmlinuz[^\n]*\btheme=dark\b", advanced):
        raise ValueError("Graphical accessibility theme entry missing")
    print("GRUB installer entries verified: primary graphical, text fallback, dark accessibility.")

if __name__ == "__main__":
    try:
        verify(Path(sys.argv[1]))
    except (ValueError, OSError) as exc:
        sys.exit(f"ERROR: {exc}")
